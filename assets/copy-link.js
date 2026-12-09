"use strict";

const copy = document.querySelector("#copy-public-link");
const shortUrl = document.querySelector("#public-short-url");
const copyFeedback = document.querySelector("#public-copy-feedback");

copy.hidden = false;
copy.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(shortUrl.value);
    copyFeedback.textContent = "Ссылка скопирована.";
  } catch {
    shortUrl.focus();
    shortUrl.select();
    copyFeedback.textContent = "Адрес выделен. Скопируйте его.";
  }
});
