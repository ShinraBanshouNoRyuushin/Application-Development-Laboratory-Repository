// Control Division — Hybrid CI Mail Bridge (Gemini Tab Content Script)

function isGeminiBusy() {
  const stopBtn = document.querySelector(
    'button[aria-label*="Stop"], button[aria-label*="stop"], button[data-test-id="stop-button"]'
  );
  return Boolean(stopBtn && stopBtn.offsetParent !== null);
}

function findPromptInput() {
  const selectors = [
    'rich-textarea div[contenteditable="true"]',
    'div.ql-editor[contenteditable="true"]',
    'div[role="textbox"][contenteditable="true"]',
    'textarea'
  ];
  for (const sel of selectors) {
    const el = document.querySelector(sel);
    if (el && el.offsetParent !== null) return el;
  }
  return null;
}

function findSendButton() {
  const selectors = [
    'button[aria-label*="Send message"]',
    'button[aria-label*="Send"]',
    'button.send-button',
    'button[data-test-id="send-button"]'
  ];
  for (const sel of selectors) {
    const btn = document.querySelector(sel);
    if (btn && !btn.disabled && btn.offsetParent !== null) return btn;
  }
  return null;
}

function injectAndSubmit(promptText) {
  if (isGeminiBusy()) {
    return { ok: false, reason: "busy" };
  }
  const input = findPromptInput();
  if (!input) {
    return { ok: false, reason: "input_not_found" };
  }

  input.focus();
  if (input.tagName === "TEXTAREA") {
    input.value = promptText;
    input.dispatchEvent(new Event("input", { bubbles: true }));
  } else {
    input.textContent = promptText;
    input.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: promptText }));
  }

  setTimeout(() => {
    const btn = findSendButton();
    if (btn) {
      btn.click();
    } else {
      input.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", bubbles: true }));
    }
  }, 150);

  return { ok: true };
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg.type === "inject_ci_prompt" && msg.payload && msg.payload.prompt_text) {
    sendResponse(injectAndSubmit(msg.payload.prompt_text));
    return true;
  }
  return false;
});
