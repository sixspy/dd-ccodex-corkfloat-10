const ViewIsoDesk = {
  props: ["canWrite"],
  data() {
    return {
      ledger: null,
      panel: [],
      err: "",
      msg: "",
      iso: { fix_code: "", circle_code: "", order_id: null, note: "" },
    };
  },
  async mounted() {
    await this.load();
  },
  methods: {
    async load() {
      try {
        const [r, p] = await Promise.all([CorkApi.returnLedger(), CorkApi.shipPanel("隔离")]);
        this.ledger = r.data;
        this.panel = p.items || [];
        const first = this.panel.find((x) => x.can_isolate);
        if (first && !this.iso.order_id) this.iso.order_id = first.id;
        this.err = "";
      } catch (e) {
        this.err = e.message;
      }
    },
    async openCircle() {
      if (!this.canWrite) return;
      try {
        await CorkApi.returnIsolate(this.iso);
        this.msg = "托盘已入隔离圈，出库主态暂不动";
        this.iso.fix_code = "";
        this.iso.circle_code = "";
        await this.load();
      } catch (e) {
        this.err = e.message;
      }
    },
    async confirm(code) {
      if (!this.canWrite) return;
      try {
        await CorkApi.returnIsolateConfirm(code);
        this.msg = "隔离圈已确认，整态隔离终结";
        await this.load();
      } catch (e) {
        this.err = e.message;
      }
    },
  },
  template: `
  <div>
    <div class="panel">
      <h2>客退回灌 · 隔离派（托盘先入隔离圈）</h2>
      <p style="font-size:.85rem;color:#5a6b60;margin-bottom:.6rem">圈内确认前出库主态维持原结果；确认后才整态改成隔离终结，粒数不回补。</p>
      <table class="data">
        <thead><tr><th>单号</th><th>粒数</th><th>状态</th><th>隔离</th><th>冲销</th></tr></thead>
        <tbody>
          <tr v-for="o in panel" :key="o.id">
            <td>{{o.order_code}}</td><td>{{o.grains_out}}</td>
            <td><span class="badge">{{o.status}}</span></td>
            <td><button class="btn ghost" :disabled="!canWrite || !o.can_isolate" @click="iso.order_id=o.id">可隔离</button></td>
            <td><button class="btn ghost" :disabled="o.can_write_off" title="本页走隔离派，冲销入口在出库页">冲销</button></td>
          </tr>
        </tbody>
      </table>
      <div class="form-row" style="margin-top:.8rem"><label>纠偏令号</label><input v-model="iso.fix_code" :disabled="!canWrite" placeholder="RF-..." /></div>
      <div class="form-row"><label>隔离圈号</label><input v-model="iso.circle_code" :disabled="!canWrite" placeholder="RC-..." /></div>
      <div class="form-row"><label>出库单 id</label><input type="number" v-model.number="iso.order_id" :disabled="!canWrite" /></div>
      <button class="btn" :disabled="!canWrite" @click="openCircle">入隔离圈</button>
    </div>
    <div class="panel">
      <h2>隔离圈台账</h2>
      <table class="data">
        <thead><tr><th>圈号</th><th>出库单</th><th>状态</th><th>扣粒</th><th></th></tr></thead>
        <tbody>
          <tr v-for="c in (ledger ? ledger.circles : [])" :key="c.id">
            <td>{{c.circle_code}}</td><td>{{c.order_id}}</td>
            <td><span class="badge">{{c.state}}</span></td><td>{{c.grains_held}}</td>
            <td><button v-if="c.state==='隔离中'" class="btn" :disabled="!canWrite" @click="confirm(c.circle_code)">圈内确认</button>
                <span v-else class="badge">已终结</span></td>
          </tr>
        </tbody>
      </table>
    </div>
    <p v-if="msg" style="color:#1f6b5c">{{msg}}</p>
    <p v-if="err" class="err">{{err}}</p>
  </div>
  `,
};
