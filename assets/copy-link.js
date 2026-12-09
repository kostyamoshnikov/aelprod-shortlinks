"use strict";

const copy = document.querySelector("#copy-public-link");
const share = document.querySelector("#share-public-link");
const shortUrl = document.querySelector("#public-short-url");
const copyFeedback = document.querySelector("#public-copy-feedback");

const fullAddress = shortUrl.value;
const compactAddress = fullAddress.replace(/^https?:\/\//, "");
shortUrl.value = compactAddress;
copy.hidden = false;

copy.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(fullAddress);
    shortUrl.value = compactAddress;
    copyFeedback.textContent = "Ссылка скопирована.";
  } catch {
    shortUrl.value = fullAddress;
    shortUrl.focus();
    shortUrl.select();
    copyFeedback.textContent = "Адрес выделен. Скопируйте его.";
  }
});

if (typeof navigator.share === "function") {
  share.hidden = false;
  share.addEventListener("click", async () => {
    try {
      await navigator.share({url: fullAddress});
    } catch (error) {
      if (error.name !== "AbortError") copyFeedback.textContent = "Скопируйте ссылку, чтобы отправить её.";
    }
  });
}
