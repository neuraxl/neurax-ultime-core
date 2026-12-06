chrome.runtime.onInstalled.addListener(async () => {
  await chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true });
});
chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message?.type === "GET_ACTIVE_PAGE") {
    chrome.tabs.query({ active: true, lastFocusedWindow: true }).then(([tab]) => {
      if (!tab?.id) return sendResponse({ error: "Onglet introuvable" });
      chrome.scripting?.executeScript;
      sendResponse({ title: tab.title || "", url: tab.url || "" });
    });
    return true;
  }
});