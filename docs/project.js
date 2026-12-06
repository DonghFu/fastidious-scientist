"use strict";

const copyButton = document.querySelector("#copy-prompt");
const prompt = document.querySelector("#install-prompt");
const status = document.querySelector("#copy-status");

if (navigator.clipboard?.writeText) {
  copyButton.hidden = false;
  copyButton.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(prompt.textContent.trim());
      status.textContent = "已复制";
    } catch {
      const selection = window.getSelection();
      selection.selectAllChildren(prompt);
      status.textContent = "已选中提示词，请使用系统快捷键复制";
    }
  });
}
