(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp;
  const byId = (id) => document.getElementById(id);
  const offline = byId("offline-screen");
  const loading = byId("loading-screen");
  const empty = byId("empty-screen");
  const app = byId("app");

  function showOnly(screen) {
    [offline, loading, empty, app].forEach((node) => node.classList.add("hidden"));
    screen.classList.remove("hidden");
  }

  async function authenticate() {
    const response = await fetch("/api/auth", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ initData: tg.initData })
    });
    const data = await response.json();
    if (!response.ok || !data.ok) {
      throw new Error(data.error || "Не удалось подтвердить Telegram.");
    }
  }

  async function getGift() {
    const requestedSlug = new URLSearchParams(window.location.search).get("gift");
    const query = requestedSlug ? `?gift=${encodeURIComponent(requestedSlug)}` : "";
    const response = await fetch(`/api/nfts${query}`, { cache: "no-store" });
    const data = await response.json();
    if (!response.ok || !data.ok) {
      throw new Error(data.error || "Не удалось загрузить NFT.");
    }
    return data.nft;
  }

  function setText(id, value, fallback = "—") {
    byId(id).textContent = value || fallback;
  }

  function setLink(id, url) {
    const element = byId(id);
    element.href = url || "#";
    element.setAttribute("aria-disabled", url ? "false" : "true");
  }

  function renderGift(gift) {
    setText("gift-name", gift.name);
    setText("gift-number", `#${gift.number}`);
    setText("collection-name", `${gift.name} ↗`);
    setText("model-name", gift.model_name);
    setText("model-rarity", gift.model_rarity, "");
    setText("backdrop-name", gift.backdrop_name);
    setText("backdrop-rarity", gift.backdrop_rarity, "");
    setText("symbol-name", gift.symbol_name);
    setText("symbol-rarity", gift.symbol_rarity, "");

    const image = byId("gift-image");
    image.alt = `${gift.name} #${gift.number}`;
    image.src = gift.image_url;
    image.onerror = () => {
      image.removeAttribute("src");
      image.style.visibility = "hidden";
    };

    setLink("telegram-link", gift.gift_url);
    setLink("info-link", gift.gift_url);
    setLink("collection-link", gift.gift_url);
    setLink("open-gift-button", gift.gift_url);

    byId("share-button").addEventListener("click", async () => {
      try {
        if (tg && tg.switchInlineQuery) {
          tg.switchInlineQuery(gift.gift_url, []);
        } else if (navigator.clipboard) {
          await navigator.clipboard.writeText(gift.gift_url);
          byId("share-button").title = "Ссылка скопирована";
        }
      } catch (_) {
        // Sharing is optional; the Telegram link remains available above.
      }
    }, { once: true });
  }

  async function init() {
    if (!tg || !tg.initData) {
      showOnly(offline);
      return;
    }

    try {
      tg.ready();
      tg.expand();
      if (tg.setHeaderColor) tg.setHeaderColor("#111214");
      if (tg.setBackgroundColor) tg.setBackgroundColor("#111214");
      if (tg.disableVerticalSwipes) tg.disableVerticalSwipes();

      await authenticate();
      const gift = await getGift();
      if (!gift) {
        showOnly(empty);
        return;
      }

      renderGift(gift);
      showOnly(app);
    } catch (error) {
      console.error("MRKT Mini App:", error);
      showOnly(offline);
    }
  }

  init();
})();
