"use strict";

const feedback = document.querySelector("#feedback");
const dialog = document.querySelector("#qr-dialog");
const canvas = document.querySelector("#qr-canvas");
const qrDownload = document.querySelector("#qr-download");
const qrUrl = document.querySelector("#qr-url");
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
  const address = destinationField.value.trim();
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
    if (destinationField.value.trim() !== address) return;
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
        const access = match.kind === "external" ? "Открытая статистика" : "Статистика для команды";
        item.append(link, ` · ${match.campaign} · ${match.channel} · ${match.placement} · ${access}${status}`);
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
  destinationField.addEventListener("input", () => {
    knownLinks.hidden = true;
    window.clearTimeout(lookupTimer);
    lookupTimer = window.setTimeout(showKnownLinks, 240);
  });
  showKnownLinks();
}

document.querySelectorAll(".copy").forEach((button) => {
  button.addEventListener("click", () => copyAddress(button.dataset.url));
});

document.querySelectorAll(".qr").forEach((button) => {
  button.addEventListener("click", () => {
    const url = button.dataset.url;
    const code = qrcode(0, "M");
    code.addData(url, "Byte");
    code.make();

    const size = code.getModuleCount();
    const margin = 4;
    const scale = 12;
    canvas.width = (size + margin * 2) * scale;
    canvas.height = canvas.width;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = "#000";
    for (let row = 0; row < size; row += 1) {
      for (let col = 0; col < size; col += 1) {
        if (code.isDark(row, col)) {
          ctx.fillRect((margin + col) * scale, (margin + row) * scale, scale, scale);
        }
      }
    }

    qrDownload.href = canvas.toDataURL("image/png");
    qrDownload.download = "aelprod-" + button.dataset.code + ".png";
    qrUrl.textContent = url;
    dialog.showModal();
  });
});
