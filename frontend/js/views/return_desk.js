const ViewReturnDesk = {
  props: ["canWrite"],
  data() {
    return {
      ledger: null,
      err: "",
      msg: "",
    };
  },
  async mounted() {
    await this.load();
  },
  methods: {
    async load() {
      try {
        const r = await CorkApi.returnLedger();
        this.ledger = r.data;
        this.err = "";
      } catch (e) {
        this.err = e.message;
      }
    },
    mirageAny(m) {
      return m && (m.written_off_mirage || m.isolating_mirage || m.reship_mirage || m.dual_active_mirage);
    },
  },
  template: `
  <div>
    <div class="panel">
      <h2>客退台账 · 回灌纠偏</h2>
      <p style="font-size:.85rem;color:#5a6b60;margin-bottom:.6rem">同一出库单冲销令与隔离圈禁止同时生效；账实命运不许双轨。</p>
      <div v-if="ledger" class="cols-2">
        <div class="stat"><span>出库单</span><strong>{{ledger.counts.orders}}</strong></div>
        <div class="stat"><span>已冲销</span><strong>{{ledger.counts.written_off}}</strong></div>
        <div class="stat"><span>隔离中</span><strong>{{ledger.counts.isolating}}</strong></div>
        <div class="stat"><span>隔离终结</span><strong>{{ledger.counts.iso_finalized}}</strong></div>
      </div>
    </div>
    <div class="panel">
      <h2>纠偏账实（按出库单）</h2>
      <table class="data">
        <thead><tr><th>单号</th><th>主态</th><th>纠偏口径</th><th>垛余</th><th>可再出</th><th>假象</th></tr></thead>
        <tbody>
          <tr v-for="e in (ledger ? ledger.entries : [])" :key="e.order.id">
            <td>{{e.order.order_code}}</td>
            <td><span class="badge">{{e.order.status}}</span></td>
            <td>{{e.is_written_off ? '已冲销' : (e.is_isolating ? '隔离中' : (e.is_iso_finalized ? '隔离终结' : '—'))}}</td>
            <td>{{e.grain_remain}}</td>
            <td>{{e.can_reship ? '是' : '否'}}</td>
            <td><span v-if="mirageAny(e.mirage)" class="err">红</span><span v-else>—</span></td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="panel">
      <h2>纠偏令 / 隔离圈流水</h2>
      <table class="data">
        <thead><tr><th>类型</th><th>令号</th><th>出库单</th><th>状态</th><th>回补粒</th></tr></thead>
        <tbody>
          <tr v-for="f in (ledger ? ledger.fixes : [])" :key="f.id">
            <td>{{f.mode}}</td><td>{{f.fix_code}}</td><td>{{f.order_id}}</td>
            <td><span class="badge">{{f.status}}</span></td><td>{{f.mode === '冲销' ? f.grains_back : '—'}}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p v-if="msg" style="color:#1f6b5c">{{msg}}</p>
    <p v-if="err" class="err">{{err}}</p>
  </div>
  `,
};
