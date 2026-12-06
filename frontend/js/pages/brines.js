/* 奶酪成熟窖 · 盐渍（含换槽双轨） */
(function () {
  const api = "/api/brines";
  const title = "盐渍";

  function formBody(el) {
    const body = {};
    new FormData(el).forEach((v, k) => { body[k] = v; });
    ["outbound", "inbound"].forEach((k) => {
      if (k in body) body[k] = body[k] === "true";
    });
    return body;
  }

  async function refresh() {
    const rows = await CC.get(api);
    CC.renderTable(document.getElementById("data-table"), rows.items || [], ["id", "status", "note"]);
    const sum = await CC.get(api + "/summary");
    document.getElementById("summary-box").textContent = JSON.stringify(sum, null, 2);
    await refreshMoves();
  }

  async function refreshMoves() {
    const rows = await CC.get(api + "/moves");
    const items = rows.items || [];
    CC.renderTable(document.getElementById("move-table"), items,
      ["id", "move_no", "press_no", "from_brine", "to_brine", "status"]);
    if (!items.length) {
      document.getElementById("move-out").textContent = "正式迁移列表为空（缺端/半迁移不落正式）";
    }
  }

  function bind() {
    CC.wireChrome();
    document.getElementById("btn-refresh").onclick = () => refresh().catch((e) => CC.flash(e, true));
    document.getElementById("action-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        await CC.post(api, formBody(e.target));
        CC.flash(title + "已写入", false);
        e.target.reset();
        await refresh();
      } catch (ex) { CC.flash(ex, true); }
    };

    // 甲路径：正式换槽，缺端整笔拒
    document.getElementById("move-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const out = await CC.post(api + "/moves", formBody(e.target));
        CC.flash("换槽正式落账：" + out.item.move_no, false);
        e.target.reset();
        await refreshMoves();
      } catch (ex) {
        CC.flash(ex, true);  // 拒因含“缺端”
      }
    };

    // 乙路径：意图沉旁路凭证
    document.getElementById("voucher-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const out = await CC.post(api + "/move-vouchers", formBody(e.target));
        CC.flash("旁路凭证已沉，id=" + out.item.id + "，状态=" + out.item.status, false);
        e.target.reset();
      } catch (ex) { CC.flash(ex, true); }
    };

    // 凭证升正：两端齐才放行
    document.getElementById("btn-promote").onclick = async () => {
      const id = document.getElementById("promote-id").value.trim();
      if (!id) { CC.flash("请填凭证 id", true); return; }
      try {
        const out = await CC.post(`${api}/move-vouchers/${id}/promote`, {});
        CC.flash("凭证升正：" + out.item.move_no, false);
        await refreshMoves();
      } catch (ex) { CC.flash(ex, true); }
    };

    document.getElementById("btn-moves").onclick = () =>
      refreshMoves().catch((e) => CC.flash(e, true));

    document.getElementById("btn-reconcile").onclick = async () => {
      try {
        const out = await CC.get(api + "/moves/reconcile");
        document.getElementById("move-out").textContent =
          (out.ok ? "账实相符：" : "对账异常：") + JSON.stringify(out, null, 2);
      } catch (ex) { CC.flash(ex, true); }
    };

    // 详情点缺端拒因
    document.getElementById("btn-move-detail").onclick = async () => {
      const id = document.getElementById("move-detail-id").value.trim();
      if (!id) { CC.flash("请填迁移 id", true); return; }
      try {
        const out = await CC.get(`${api}/moves/${id}`);
        const it = out.item;
        const text = JSON.stringify(it, null, 2) +
          (it.reject_reason ? `\n拒因：${it.reject_reason}` : "") +
          (it.legs && it.legs.length ? `\n双端：${JSON.stringify(it.legs)}` : "\n边账：零（半迁移不落边账）");
        document.getElementById("move-out").textContent = text;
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
