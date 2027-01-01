"use strict";
// 曲ページ（kyoku/<曲名>/）の表示切り替え。ページは scripts/build_pages.py が作る
const bodyEl = document.getElementById("body");
const views = document.querySelectorAll("button[data-view]");
views.forEach(b => b.addEventListener("click", () => {
  bodyEl.dataset.view = b.dataset.view;
  views.forEach(x => x.setAttribute("aria-pressed", x === b));
}));
