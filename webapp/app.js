(() => {
  "use strict";

  const telegram = window.Telegram && window.Telegram.WebApp;
  if (!telegram) return;

  try {
    telegram.ready();
    telegram.expand();
    if (telegram.setHeaderColor) telegram.setHeaderColor("#292a2e");
    if (telegram.setBackgroundColor) telegram.setBackgroundColor("#18191b");
    if (telegram.disableVerticalSwipes) telegram.disableVerticalSwipes();
  } catch (error) {
    // The static 404 screen remains visible in older Telegram clients.
  }
})();
