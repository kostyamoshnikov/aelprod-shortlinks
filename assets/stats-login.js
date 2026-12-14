(() => {
  "use strict";
  const params = new URLSearchParams(location.hash.slice(1));
  const data = params.get("tgWebAppData");
  if (!data) return;
  const form = document.getElementById("stats-login");
  form.elements.data.value = data;
  form.elements.access.value = new URLSearchParams(location.search).get("access") === "1" ? "1" : "";
  history.replaceState(null, "", location.pathname);
  document.getElementById("stats-message").textContent = "Проверяем доступ…";
  form.submit();
})();
