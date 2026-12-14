function refresh() {
  chrome.runtime.sendMessage({ type: "get_status" }, (res) => {
    if (!res) return;
    const st = document.getElementById("wsState");
    st.textContent = res.connected ? "CONNECTED" : "OFFLINE (Cloud Fallback)";
    st.className = res.connected ? "ok" : "warn";
    document.getElementById("qDepth").textContent = String(res.queueDepth || 0);
    document.getElementById("pinnedUrl").textContent = "Pinned: " + (res.pinnedUrl || "—");
  });
}

document.getElementById("pinBtn").addEventListener("click", async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (tab && tab.url && tab.url.startsWith("https://gemini.google.com/")) {
    chrome.runtime.sendMessage({ type: "pin_url", url: tab.url }, () => refresh());
  }
});

document.getElementById("reconnBtn").addEventListener("click", () => {
  chrome.runtime.sendMessage({ type: "reconnect" }, () => setTimeout(refresh, 400));
});

refresh();
