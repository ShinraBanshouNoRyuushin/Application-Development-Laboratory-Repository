// Control Division — Hybrid CI Mail Bridge (MV3 Service Worker)
const DEFAULT_WS_URL = "ws://127.0.0.1:8765";
let ws = null;
let connected = false;
let queue = [];
let dispatching = false;

async function loadState() {
  const data = await chrome.storage.local.get(["wsUrl", "pinnedUrl", "queue"]);
  if (Array.isArray(data.queue)) {
    queue = data.queue;
  }
  return {
    wsUrl: data.wsUrl || DEFAULT_WS_URL,
    pinnedUrl: data.pinnedUrl || "https://gemini.google.com/app",
  };
}

async function saveQueue() {
  await chrome.storage.local.set({ queue });
}

async function connectWs() {
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
    return;
  }
  const { wsUrl } = await loadState();
  try {
    ws = new WebSocket(wsUrl);
  } catch (e) {
    connected = false;
    return;
  }

  ws.onopen = () => {
    connected = true;
    chrome.storage.local.set({ wsConnected: true });
    processQueue();
  };

  ws.onmessage = async (evt) => {
    try {
      const msg = JSON.parse(evt.data);
      if (msg.type === "ci_email" && msg.prompt_text) {
        const dup = queue.some((q) => (msg.uid && q.uid === msg.uid) || (msg.message_id && q.message_id === msg.message_id));
        if (!dup) {
          queue.push(msg);
          await saveQueue();
        }
        processQueue();
      }
    } catch (_) {}
  };

  ws.onclose = () => {
    connected = false;
    ws = null;
    chrome.storage.local.set({ wsConnected: false });
  };

  ws.onerror = () => {
    connected = false;
  };
}

async function findTargetTab() {
  const { pinnedUrl } = await loadState();
  const tabs = await chrome.tabs.query({ url: "https://gemini.google.com/*" });
  if (!tabs.length) return null;
  const exact = tabs.find((t) => t.url && t.url.startsWith(pinnedUrl));
  return exact || tabs[0];
}

async function processQueue() {
  if (dispatching || !queue.length) return;
  dispatching = true;
  try {
    const tab = await findTargetTab();
    if (!tab || !tab.id) return;

    const item = queue[0];
    const resp = await chrome.tabs.sendMessage(tab.id, {
      type: "inject_ci_prompt",
      payload: item,
    });

    if (resp && resp.ok) {
      queue.shift();
      await saveQueue();
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: "ack", uid: item.uid, message_id: item.message_id }));
      }
    }
  } catch (_) {
    // Tab busy or not ready yet; alarm will retry cleanly
  } finally {
    dispatching = false;
  }
}

chrome.runtime.onInstalled.addListener(() => {
  chrome.alarms.create("bridgeKeepAlive", { periodInMinutes: 0.25 });
  connectWs();
});

chrome.runtime.onStartup.addListener(() => {
  chrome.alarms.create("bridgeKeepAlive", { periodInMinutes: 0.25 });
  connectWs();
});

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === "bridgeKeepAlive") {
    connectWs();
    processQueue();
  }
});

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg.type === "get_status") {
    loadState().then((st) => {
      sendResponse({ connected, queueDepth: queue.length, pinnedUrl: st.pinnedUrl, wsUrl: st.wsUrl });
    });
    return true;
  }
  if (msg.type === "pin_url" && msg.url) {
    chrome.storage.local.set({ pinnedUrl: msg.url }).then(() => {
      sendResponse({ ok: true });
      processQueue();
    });
    return true;
  }
  if (msg.type === "reconnect") {
    connectWs().then(() => sendResponse({ ok: true }));
    return true;
  }
  return false;
});

connectWs();
