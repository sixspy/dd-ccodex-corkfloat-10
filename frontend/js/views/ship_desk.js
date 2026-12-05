const ViewShipDesk = {
  props: ["canWrite"],
  data() {
    return {
      stacks: [],
      orders: [],
      panel: [],
      err: "",
      msg: "",
      sh: { order_code: "", stack_id: null, grains_out: 100, customer: "精品酒窖C001" },
      wo: { fix_code: "", order_id: null, note: "" },
    };
  },
  async mounted() {
    await this.load();
  },
  methods: {
    async load() {
      try {
        const [a, b, p] = await Promise.all([
          CorkApi.stacks(),
          CorkApi.ships(),
          CorkApi.shipPanel("冲销"),
        ]);
        this.stacks = a.items || [];
        this.orders = b.items || [];
        this.panel = p.items || [];
        if (!this.sh.stack_id && this.stacks.length) this.sh.stack_id = this.stacks[0].id;
        const first = this.panel.find((x) => x.can_write_off);
        if (first && !this.wo.order_id) this.wo.order_id = first.id;
        this.err = "";
      } catch (e) {
        this.err = e.message;
      }
    },
    async ship() {
      if (!this.canWrite) return;
      try {
        await CorkApi.ship(this.sh);
        this.msg = "已扣垛出库";
        this.sh.order_code = "";
        await this.load();
      } catch (e) {
        this.err = e.message;
      }
    },
    async issueWriteOff() {
      if (!this.canWrite) return;
      try {
        await CorkApi.returnWriteOff(this.wo);
        this.msg = "整托冲销已完成，出库账已回滚";
        this.wo.fix_code = "";
        await this.load();
      } catch (e) {
        this.err = e.message;
      }
    },
    canWriteOff(row) {
      return row.can_write_off;
    },
  },
  template: `
  <div>
    <div class="panel">
      <h2>出库扣粒</h2>
      <p style="font-size:.85rem;color:#5a6b60;margin-bottom:.6rem">须合格检选 + 消毒结批 + 垛余充足；扣减后余粒即时回写。</p>
      <div class="form-row"><label>出库单号</label><input v-model="sh.order_code" :disabled="!canWrite" /></div>
      <div class="form-row"><label>垛 id</label><input type="number" v-model.number="sh.stack_id" :disabled="!canWrite" /></div>
      <div class="form-row"><label>扣减粒数</label><input type="number" v-model.number="sh.grains_out" :disabled="!canWrite" /></div>
      <div class="form-row"><label>客户</label><input v-model="sh.customer" :disabled="!canWrite" /></div>
      <button class="btn" :disabled="!canWrite" @click="ship">扣垛发运</button>
    </div>
    <div class="panel">
      <h2>客退回灌 · 冲销派（整托冲掉出库账）</h2>
      <p style="font-size:.85rem;color:#5a6b60;margin-bottom:.6rem">同一出库单冲销与隔离二选一；已冲销、隔离中、隔离终结一律置灰，不得再点亮。</p>
      <table class="data">
        <thead><tr><th>单号</th><th>粒数</th><th>客户</th><th>状态</th><th>纠偏</th><th>冲销</th><th>隔离</th></tr></thead>
        <tbody>
          <tr v-for="o in panel" :key="o.id">
            <td>{{o.order_code}}</td><td>{{o.grains_out}}</td><td>{{o.customer}}</td>
            <td><span class="badge">{{o.status}}</span></td>
            <td>{{o.fix_status || '—'}}</td>
            <td><button class="btn ghost" :disabled="!canWrite || !o.can_write_off" @click="wo.order_id=o.id">可冲销</button></td>
            <td><button class="btn ghost" :disabled="!o.can_isolate" title="本页走冲销派，隔离入口在隔离页">隔离</button></td>
          </tr>
        </tbody>
      </table>
      <div class="form-row" style="margin-top:.8rem"><label>冲销令号</label><input v-model="wo.fix_code" :disabled="!canWrite" placeholder="RF-..." /></div>
      <div class="form-row"><label>出库单 id</label><input type="number" v-model.number="wo.order_id" :disabled="!canWrite" /></div>
      <button class="btn" :disabled="!canWrite" @click="issueWriteOff">整托冲销</button>
    </div>
    <div class="cols-2">
      <div class="panel">
        <h2>可发垛位</h2>
        <table class="data">
          <thead><tr><th>id</th><th>垛号</th><th>余粒</th></tr></thead>
          <tbody>
            <tr v-for="s in stacks" :key="s.id">
              <td>{{s.id}}</td><td>{{s.stack_code}}</td><td>{{s.grain_remain}}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="panel">
        <h2>出库单</h2>
        <table class="data">
          <thead><tr><th>单号</th><th>粒数</th><th>客户</th></tr></thead>
          <tbody>
            <tr v-for="o in orders" :key="o.id">
              <td>{{o.order_code}}</td><td>{{o.grains_out}}</td><td>{{o.customer}}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
    <p v-if="msg" style="color:#1f6b5c">{{msg}}</p>
    <p v-if="err" class="err">{{err}}</p>
  </div>
  `,
};
