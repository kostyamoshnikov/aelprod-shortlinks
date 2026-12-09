"use strict";

const copy = document.querySelector("#copy-public-link");
const shortUrl = document.querySelector("#public-short-url");
const copyFeedback = document.querySelector("#public-copy-feedback");

const fullAddress = shortUrl.value;
shortUrl.value = fullAddress.replace(/^https?:\/\//, "");
copy.hidden = false;
copy.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(fullAddress);
    copyFeedback.textContent = "Ссылка скопирована.";
  } catch {
    shortUrl.value = fullAddress;
    shortUrl.focus();
    shortUrl.select();
    copyFeedback.textContent = "Адрес выделен. Скопируйте его.";
  }
});
