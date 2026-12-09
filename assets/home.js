"use strict";

const linkForm = document.querySelector("#link-entry");
const addressField = document.querySelector("#link");
const shortenButton = document.querySelector("#prepare-short-link");
const verifyButton = document.querySelector("#verify-short-link");
const shortHosts = new Set([...linkForm.dataset.shortHosts.split(" "), window.location.hostname]);
const shortCode = /^[a-z0-9][a-z0-9-]{0,47}$/;

function linkAction() {
  const text = addressField.value.trim();
  if (shortCode.test(text)) return {verify: true};
  if (!text || text.startsWith("/") || /\s|\\/.test(text)) return null;
  const absolute = /^[a-z][a-z0-9+.-]*:\/\//i.test(text) ? text : "https://" + text;
  if (!/^https?:\/\/[^/]/i.test(absolute)) return null;
  try {
    const url = new URL(absolute);
    const hostname = url.hostname.replace(/\.$/, "");
    if (url.username || url.password) return null;
    if (shortHosts.has(hostname)) return {verify: true};
    if (hostname.includes(".") || hostname.startsWith("[")) return {destination: absolute};
  } catch {
    // Let the form show the address error.
  }
  return null;
}

function updateAction() {
  addressField.setCustomValidity("");
  const isShortLink = Boolean(linkAction()?.verify);
  shortenButton.hidden = shortenButton.disabled = isShortLink;
  verifyButton.hidden = verifyButton.disabled = !isShortLink;
  linkForm.action = isShortLink ? "/check" : "/api/shorten";
  linkForm.method = isShortLink ? "get" : "post";
}

linkForm.addEventListener("submit", (event) => {
  if (linkAction()) return;
  event.preventDefault();
  addressField.setCustomValidity("Вставьте адрес страницы или короткую ссылку Аэлиты.");
  addressField.reportValidity();
});

addressField.addEventListener("input", updateAction);
window.addEventListener("pageshow", updateAction);
updateAction();
