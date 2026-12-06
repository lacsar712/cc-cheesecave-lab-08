/* 奶酪成熟窖 · 上架入窖 */
(function () {
  const api = "/api/racks";
  const title = "上架入窖";
  async function refresh() {
    const rows = await CC.get(api);
    CC.renderTable(document.getElementById("data-table"), rows.items || [], ["id", "status", "note"]);
    const sum = await CC.get(api + "/summary");
    document.getElementById("summary-box").textContent = JSON.stringify(sum, null, 2);
  }
  function bind() {
    CC.wireChrome();
    document.getElementById("btn-refresh").onclick = () => refresh().catch((e) => CC.flash(e, true));
    document.getElementById("action-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const fd = new FormData(e.target);
        const body = {};
        fd.forEach((v, k) => { body[k] = v; });
        await CC.post(api, body);
        CC.flash(title + "已写入", false);
        e.target.reset();
        await refresh();
      } catch (ex) { CC.flash(ex, true); }
    };
    document.getElementById("btn-cross").onclick = async () => {
      try {
        const ref = document.getElementById("cross-ref").value.trim();
        const out = await CC.get("/api/gate/snapshot?ref=" + encodeURIComponent(ref));
        document.getElementById("cross-out").textContent = JSON.stringify(out, null, 2);
        CC.renderReadiness(document.getElementById("readiness-box"), out.readiness);
      } catch (ex) { CC.flash(ex, true); }
    };
    document.getElementById("btn-readiness").onclick = async () => {
      try {
        const out = await CC.get("/api/racks/readiness");
        const html = (out.checks || []).map(c =>
          `<div class="chip ${c.ok ? "ok" : "warn"}">${c.title}: ${c.ok ? "齐套绿" : "阻断红"}</div> <span class="muted">${c.detail}</span><br/>`
        ).join("");
        document.getElementById("rack-readiness").innerHTML =
          `<p>${out.summary_zh || ""}</p>` + html +
          (out.half_moves && out.half_moves.length
            ? `<p class="muted">未闭合单端凭证 ${out.half_moves.length} 笔，库存挂旧槽，禁止刷绿</p>` : "");
      } catch (ex) { CC.flash(ex, true); }
    };
    document.getElementById("btn-inv").onclick = async () => {
      const press = document.getElementById("inv-press").value.trim();
      if (!press) { CC.flash("请填 press_no", true); return; }
      try {
        const out = await CC.get("/api/racks/inventory/" + encodeURIComponent(press));
        document.getElementById("inv-out").textContent = JSON.stringify(out, null, 2);
      } catch (ex) { CC.flash(ex, true); }
    };
  }
  function start() {
    bind();
    setTimeout(async () => {
      try { await CC.boot(title); await refresh(); }
      catch (e) { CC.flash(e, true); }
    }, 50);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
