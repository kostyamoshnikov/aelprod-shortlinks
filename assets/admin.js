"use strict";

const feedback = document.querySelector("#feedback");
const destinationField = document.querySelector('.issue-form input[name="destination"]');
const knownLinks = document.querySelector("#known-links");
let lookupTimer;

async function copyAddress(url, message = feedback) {
  try {
    await navigator.clipboard.writeText(url);
    message.textContent = "Ссылка скопирована.";
  } catch {
    message.textContent = url;
  }
}

try {
  const pendingDestination = sessionStorage.getItem("aelprod:pending-destination");
  if (pendingDestination !== null) {
    sessionStorage.removeItem("aelprod:pending-destination");
    if (destinationField && !destinationField.value) destinationField.value = pendingDestination;
  }
} catch {
  // The address can still be pasted directly into the form.
}

async function showKnownLinks() {
  const address = (destinationField.dataset.effective ?? destinationField.value.trim());
  knownLinks.hidden = true;
  if (!address || !destinationField.checkValidity()) return;

  const csrf = destinationField.form.elements.namedItem("csrf").value;
  try {
    const response = await fetch("/admin/matches", {
      method: "POST",
      body: new URLSearchParams({destination: address, csrf}),
      cache: "no-store",
    });
    if (!response.ok) return;
    const { matches } = await response.json();
    if ((destinationField.dataset.effective ?? destinationField.value.trim()) !== address) return;
    knownLinks.replaceChildren();
    if (matches.length) {
      const heading = document.createElement("strong");
      heading.textContent = "Уже выпущенные ссылки";
      const list = document.createElement("ul");
      const message = document.createElement("output");
      message.setAttribute("aria-live", "polite");
      for (const match of matches) {
        const item = document.createElement("li");
        const link = document.createElement("a");
        link.href = `/check/${encodeURIComponent(match.code)}`;
        link.textContent = match.code;
        const status = match.active ? "" : " · Отключена";
        const kind = match.kind === "external" ? "Внешняя ссылка" : "Ссылка Аэлиты";
        item.append(link, ` · ${match.campaign} · ${match.channel} · ${match.placement} · ${kind}${status}`);
        if (match.active) {
          const button = document.createElement("button");
          button.type = "button";
          button.className = "text-button";
          button.textContent = "Копировать";
          const shortUrl = new URL("/" + encodeURIComponent(match.code), window.location.origin).href;
          button.addEventListener("click", () => copyAddress(shortUrl, message));
          item.append(" ", button);
        }
        list.append(item);
      }
      knownLinks.append(heading, list, message);
    } else {
      knownLinks.textContent = "Для этого адреса пока нет коротких ссылок.";
    }
    knownLinks.hidden = false;
  } catch {
    // The issue form still checks for an existing link on submission.
  }
}

if (destinationField && knownLinks) {
  destinationField.addEventListener("destinationchange", () => {
    knownLinks.hidden = true;
    window.clearTimeout(lookupTimer);
    lookupTimer = window.setTimeout(showKnownLinks, 240);
  });
  showKnownLinks();
}

document.querySelectorAll(".copy").forEach((button) => {
  button.addEventListener("click", async () => {
    await copyAddress(button.dataset.url);
    const previous = button.textContent;
    if (feedback.textContent === button.dataset.url) {
      feedback.scrollIntoView({block: "nearest"});
    } else if (previous !== "Скопировано") {
      button.textContent = "Скопировано";
      window.setTimeout(() => { button.textContent = previous; }, 1800);
    }
  });
});
