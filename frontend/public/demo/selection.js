'use strict';

const roles = {
  oem: '整机 / 成品代工', manufacturer: '来图 / 来样加工',
  manufacturing_service: '定制服务商', distributor: '现货供货',
};
const scenarios = [
  ['工控整机', { product: '工业电脑', market: '德国', industry: '电脑与电子', role: 'oem', batchQty: 100, unit: '台', sampleQty: 2, requirements: '定制内存、存储和机身标识。先核对样机周期，再确认整机测试和德文包装。' }],
  ['针织服装', { product: '针织服装', market: '法国', industry: '纺织服装', role: 'oem', batchQty: 600, unit: '件', sampleQty: 3, requirements: '三色各 200 件，核对尺码表、面料成分、样衣及包装。' }],
  ['铝外壳', { product: '铝制外壳', market: '德国', industry: '工业加工', role: 'manufacturer', batchQty: 50, unit: '件', sampleQty: 2, requirements: '6061 铝，CNC 加工，需铝件阳极氧化，公差待图纸确认。' }],
  ['礼盒内托', { product: '礼盒', market: '英国', industry: '包装', role: 'manufacturing_service', batchQty: 300, unit: '套', sampleQty: 5, requirements: '硬盒加内托，核对盒型尺寸、品牌印刷和抗压。' }],
  ['陶瓷零件', { product: '氧化铝陶瓷', market: '德国', industry: '工业陶瓷', role: 'manufacturer', batchQty: 200, unit: '件', sampleQty: 5, requirements: '核对材料牌号、成型工艺、尺寸公差与检查报告。' }],
  ['采购 CPU', { product: 'CPU', market: '新加坡', industry: '电脑与电子', role: 'distributor', batchQty: 100, unit: '件', requirements: '自组装项目，仅询同一完整型号、批次和到货条件。' }],
  ['电路板打样', { product: 'PCBA', market: '德国', industry: '电脑与电子', role: 'manufacturer', batchQty: 40, unit: '件', sampleQty: 5, requirements: 'SMT 贴片和原型试制。确认物料是否自供、测试范围和后续批量报价。' }],
];
const byId = id => document.getElementById(id);
const form = byId('brief');
let records = [];
let suggestions = [];
let chosen = new Set();
let loading = false;
let revision = 0;

function element(tag, text, parent) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (parent) parent.append(node);
  return node;
}

function readBrief() {
  const val = name => form.elements.namedItem(name).value.trim();
  return {
    product: val('product'), market: val('market'), role: val('role'),
    batchQty: Number(val('batchQty')) || null, unit: val('unit'), sampleQty: Number(val('sampleQty')) || null,
    batchDate: val('batchDate') || null, requirements: val('requirements'),
  };
}

function key(label) { return label.toLowerCase().replace(/\s/g, ''); }

function analyzeRules(caps, brief, industry) {
  const product = key(brief.product);
  if (!product) return [];
  return caps.filter(item => item.role === brief.role && (!industry || item.industry === industry))
    .map(item => ({
      id: item.id,
      matchedProducts: item.products.filter(label => key(label).includes(product) || product.includes(key(label))),
      matchedProcesses: item.processes.filter(label => key(brief.requirements).includes(key(label))),
      gaps: [item.unit !== brief.unit ? '数量单位待核对' : '起订量待询', '报价和批量排期待询',
        ...(brief.sampleQty ? ['样机费用与交期待询'] : [])],
    }))
    .filter(row => row.matchedProducts.length)
    .sort((a, b) => b.matchedProcesses.length - a.matchedProcesses.length);
}

function render() {
  const cards = byId('cards');
  const selection = byId('comparison');
  cards.replaceChildren();
  selection.replaceChildren();
  if (!suggestions.length) element('p', '暂无符合条件的候选，请调整产品名称或合作方式。', cards);
  for (const row of suggestions) {
    const item = records.find(entry => entry.id === row.id);
    if (!item) continue;
    const card = element('article', '', cards);
    card.className = 'card';
    element('h3', item.name, card);
    element('p', roles[item.role] + ' · ' + item.industry, card);
    element('p', '资料交集：' + [...row.matchedProducts, ...row.matchedProcesses].join('、'), card);
    element('p', row.gaps.join(' · '), card);
    const source = element('a', item.source, card);
    source.href = item.sourceUrl;
    source.target = '_blank';
    source.rel = 'noreferrer';
    const label = element('label', '', card);
    label.className = 'inline';
    const checkbox = element('input', '', label);
    checkbox.type = 'checkbox';
    checkbox.checked = chosen.has(row.id);
    label.append('加入备选');
    checkbox.addEventListener('change', () => {
      if (checkbox.checked) chosen.add(row.id);
      else chosen.delete(row.id);
      renderComparison();
    });
  }
  renderComparison();
}

function renderComparison() {
  const box = byId('comparison');
  box.replaceChildren();
  const selected = records.filter(row => chosen.has(row.id));
  byId('download').disabled = !selected.length;
  if (!selected.length) { element('p', '选中候选后可并排比较。', box); return; }
  const table = element('table', '', box);
  const header = element('tr', '', element('thead', '', table));
  for (const name of ['候选', '公开能力', '报价', '接单与排期']) element('th', name, header);
  const body = element('tbody', '', table);
  for (const item of selected) {
    const row = body.insertRow();
    for (const value of [item.name, item.processes.join('、'), '待询', '待书面确认']) element('td', value, row);
  }
}

async function analyze(useAI) {
  const id = ++revision;
  const brief = readBrief();
  const industry = byId('industry').value;
  chosen = new Set();
  suggestions = analyzeRules(records, brief, industry);
  render();
  byId('status').textContent = '已按公开资料和合作方式筛选。';
  if (!useAI || !suggestions.length) return;
  byId('status').textContent = '正在请求 DeepSeek 排序…';
  try {
    const response = await fetch('/api/v1/public/sourcing-assistant/analyze', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ brief, industry, demo: false, useAI: true }),
    });
    const result = await response.json();
    if (id !== revision) return;
    if (response.status === 429) {
      byId('status').textContent = '体验人数较多，请一分钟后再试。当前显示目录筛选结果。';
      return;
    }
    if (result.code !== 0 || result.data.mode !== 'deepseek') throw new Error('fallback');
    const onPage = new Map(suggestions.map(row => [row.id, row]));
    const ordered = result.data.candidates.filter(row => onPage.has(row.id));
    if (ordered.length) suggestions = ordered;
    render();
    byId('status').textContent = 'DeepSeek 已根据目录调整候选顺序。';
  } catch {
    if (id === revision) byId('status').textContent = 'DeepSeek 暂不可用。当前结果来自公开目录规则，可继续选厂。';
  }
}

function useScenario(index) {
  const values = scenarios[index][1];
  for (const name of ['product', 'market', 'industry', 'role', 'batchQty', 'unit', 'sampleQty', 'batchDate', 'requirements']) {
    form.elements.namedItem(name).value = values[name] ?? '';
  }
  byId('scenarios').querySelectorAll('button').forEach((button, i) => button.setAttribute('aria-pressed', String(i === index)));
  void analyze(false);
}

function download() {
  const brief = readBrief();
  const blocks = records.filter(item => chosen.has(item.id)).map(item => [
    '询价对象：' + item.name, '资料来源：' + item.sourceUrl, '产品：' + brief.product, '目标市场：' + (brief.market || '待定'),
    '首批：' + brief.batchQty + ' ' + brief.unit, '样机：' + (brief.sampleQty || '待询'),
    '交付日期：' + (brief.batchDate || '待商议'), '规格与工艺：' + brief.requirements,
    '请分别确认起订量、样机费、模具费、批量单价、排期和交货条件。',
  ].join('\r\n'));
  const url = URL.createObjectURL(new Blob(['\ufeff' + blocks.join('\r\n\r\n')], { type: 'text/plain;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'OUTSEA-逐厂询价草稿.txt';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function start() {
  loading = true;
  try {
    const bundled = document.getElementById('factory-catalog');
    if (bundled) {
      records = JSON.parse(bundled.textContent).capabilities;
    } else {
      const response = await fetch('./factory-directory.json');
      if (!response.ok) throw new Error('directory');
      records = (await response.json()).capabilities;
    }
    for (const [id, name] of Object.entries(roles)) element('option', name, byId('role')).value = id;
    for (const industry of new Set(records.map(item => item.industry))) element('option', industry, byId('industry'));
    scenarios.forEach(([name], index) => {
      const button = element('button', name, byId('scenarios'));
      button.addEventListener('click', () => useScenario(index));
    });
    useScenario(0);
  } catch { byId('status').textContent = '厂商目录暂未加载，请从站点打开此演示并刷新。'; }
  finally { loading = false; }
}

form.addEventListener('submit', event => { event.preventDefault(); if (!loading && records.length) void analyze(true); });
form.addEventListener('input', () => {
  revision += 1;
  chosen.clear();
  suggestions = [];
  byId('cards').replaceChildren();
  renderComparison();
  byId('status').textContent = '需求已调整，请重新分析。';
});
byId('download').addEventListener('click', download);
void start();
