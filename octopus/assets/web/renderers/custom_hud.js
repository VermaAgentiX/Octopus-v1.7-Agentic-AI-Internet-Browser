(function () {
  window.OctopusViz.register("custom_hud", {
    render(root, payload) {
      const { escapeHtml } = window.OctopusViz;
      const html = String(payload.html || "");
      const css = String(payload.css || "");
      const js = String(payload.js || "");

      const srcdoc = `<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8" />
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src https: http: data:;" />
<style>
  :root {
    --cyan: #00E5FF;
    --turquoise: #00FFD1;
    --amber: #FF9D35;
    --text: #DFFCF8;
    --muted: #83BFCB;
  }
  * { box-sizing: border-box; }
  html, body {
    margin: 0; padding: 4px;
    background: transparent;
    color: var(--text);
    font-family: "Segoe UI", system-ui, sans-serif;
  }
  ${css.replace(/<\/style/gi, "<\\/style")}
</style>
</head>
<body>
${html}
${js ? `<script>${js.replace(/<\/script/gi, "<\\/script")}</script>` : ""}
</body>
</html>`;

      root.innerHTML = `
        <iframe id="custom-hud-frame" sandbox="allow-scripts" allowtransparency="true"
          style="width:100%;height:calc(100vh - 20px);min-height:220px;border:none;background:transparent;"></iframe>
      `;
      const frame = document.getElementById("custom-hud-frame");
      if (frame) {
        frame.setAttribute("srcdoc", srcdoc);
      } else {
        root.innerHTML = `<div class="hud-panel">${escapeHtml("Failed to initialize custom HUD sandbox.")}</div>`;
      }
    },
  });
})();
