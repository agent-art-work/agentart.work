// Optional convenience: reading and manual copying work without JavaScript.
const button = document.getElementById('copy-agent-prompt');
const prompt = document.getElementById('agent-prompt');
const status = document.getElementById('prompt-copy-status');

if (button && prompt && status) {
  button.addEventListener('click', async () => {
    button.disabled = true;
    status.textContent = 'Copying…';
    try {
      await navigator.clipboard.writeText(prompt.textContent);
      status.textContent = 'Copied. Paste it into your agent, then add your question.';
    } catch {
      prompt.focus();
      const selection = window.getSelection();
      const range = document.createRange();
      range.selectNodeContents(prompt);
      selection.removeAllRanges();
      selection.addRange(range);
      status.textContent = 'Copy the selected prompt manually, then paste it into your agent.';
    } finally {
      button.disabled = false;
    }
  });
  button.hidden = false;
}

// The definition page offers the same plain character for reuse in other works.
const symbol = document.querySelector('.art-glyph');
if (symbol && navigator.clipboard?.writeText) {
  const copySymbol = document.createElement('button');
  copySymbol.type = 'button';
  copySymbol.textContent = 'Copy symbol';
  copySymbol.setAttribute('aria-live', 'polite');
  let reset;
  copySymbol.addEventListener('click', async () => {
    clearTimeout(reset);
    try {
      await navigator.clipboard.writeText(symbol.textContent);
      copySymbol.textContent = 'Copied';
    } catch {
      window.getSelection()?.selectAllChildren(symbol);
      copySymbol.textContent = 'Copy manually';
    }
    reset = setTimeout(() => { copySymbol.textContent = 'Copy symbol'; }, 2500);
  });
  symbol.after(copySymbol);
}
