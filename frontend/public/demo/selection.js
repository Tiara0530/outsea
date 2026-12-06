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
const cartKey = 'outsea:public-inquiry-cart:v1';
let cart = [];
let activeRequest = '';
let detailItem = null;
let quoteLine = null;
let searchRequest = null;
let revision = 0;
let lastBrief = null;
let searchSnapshot = null;
let pendingQuestion = '';
let baseRecords = [];
let references = [];
let searchedPages = [];
let marketPrices = [];
const steps = [];
const landingPlaceholder = byId('query').placeholder;
const reveal = () => document.body.classList.remove('landing');

function element(tag, text, parent) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (parent) parent.append(node);
  return node;
}

let readingRound;
let editingArticle;
let readingQuestions = {};
try { readingQuestions = JSON.parse(localStorage.getItem('outsea:reading-questions')) || {}; } catch {}
const readingPanel = byId('zhihu-reading');
const readingCards = readingPanel.querySelector('#zhihu-reading-cards');
const readingRetry = readingPanel.querySelector('button');
const questionDialog = byId('reading-question');
const questionInput = byId('reading-question-form').elements.question;

const generalReading = {
  title:'1688上怎么找靠谱的供应商? 3 个硬指标看穿工厂实力',
  author:'Sorftime（机构号）', url:'https://zhuanlan.zhihu.com/p/2069356235779052798',
  topic:'小单试货', scope:'通用采购参考',
  reason:'原文以 1688 拿货为例。可借用其中的小单试货方法，向候选厂商核对样品与大货的验收标准。',
  question:'能否先小批量试单？请列出样品与大货的验收标准，以及后续补货周期。',
};

function beginReading(brief) {
  readingRound = {id:crypto.randomUUID(), brief, status:'loading', articles:[]};
  void loadReading(readingRound);
}

async function loadReading(round) {
  round.status = 'loading';
  paintReading();
  try {
    const response = await fetch('/api/v1/public/sourcing-assistant/zhihu-reading', {
      method:'POST', headers:{'Content-Type':'application/json'}, signal:AbortSignal.timeout(120000),
      body:JSON.stringify({...round.brief, role:round.brief.role || null}),
    });
    const payload = await response.json();
    if (!response.ok || !Array.isArray(payload.data?.articles)) throw Error();
    Object.assign(round, payload.data);
  } catch { round.status = 'unavailable'; }
  if (readingRound === round) paintReading();
}

function paintReading() {
  const round = readingRound;
  readingPanel.hidden = !round && !searchRequest;
  readingCards.replaceChildren();
  const status = byId('zhihu-reading-status');
  if (!round) {
    readingRetry.hidden = true;
    status.textContent = searchRequest ? '正在整理采购需求，随后查找相关选文…' : '';
    return;
  }
  readingRetry.hidden = round.status !== 'unavailable';
  status.textContent = round.status === 'loading' ? '正在查找与本单有关的知乎经验…' :
    round.status === 'unavailable' ? '实时检索暂不可用，已选用通用采购参考。' :
    round.status === 'empty' ? '本轮选入 1 篇通用采购参考' : '本轮选入 ' + round.articles.length + ' 篇';
  const articles = round.articles.length ? round.articles : [generalReading];
  for (const article of articles) {
    const card = element('article', '', readingCards);
    element('small', article.topic + ' · ' + article.scope, card);
    element('h4', article.title, card);
    const meta = [article.author, article.publishedAt].filter(Boolean).join(' · ');
    const discussion = article.url.match(/\/question\/(\d+)\/answer\//)?.[1];
    const shared = discussion && round.articles.some(other => other !== article && other.url.includes('/question/' + discussion + '/answer/'));
    if (meta || shared) element('small', [meta, shared && '来自同一讨论'].filter(Boolean).join(' · '), card);
    if (article.quote) element('blockquote', article.quote, card);
    element('p', (article === generalReading ? '采购参考 · ' : 'AI 阅读理由 · ') + article.reason, card);
    const actions = element('div', '', card);
    actions.className = 'actions';
    sourceLink(actions, '去知乎看原文 ↗', article.url);
    const saved = readingQuestions[round.id]?.[article.url];
    element('button', saved ? '编辑询价问题' : '加入询价问题', actions).onclick =
      () => editReadingQuestion(round.id, article);
  }
}

function editReadingQuestion(roundId, article) {
  const saved = readingQuestions[roundId]?.[article.url];
  editingArticle = {roundId, article};
  questionInput.value = saved?.question || article.question;
  byId('reading-question-source').textContent = article.title;
  byId('reading-question-remove').hidden = !saved;
  questionDialog.showModal();
}
readingRetry.onclick = () => loadReading(readingRound);
function saveReadingQuestion(remove) {
  const {roundId, article} = editingArticle;
  const questions = readingQuestions[roundId] ||= {};
  if (remove) delete questions[article.url];
  else questions[article.url] = {title:article.title, question:questionInput.value.trim(), url:article.url};
  try { localStorage.setItem('outsea:reading-questions', JSON.stringify(readingQuestions)); }
  catch { byId('status').textContent = '草稿仅在当前页面保存，请在离开前下载。'; }
  questionDialog.close();
  paintReading();
  renderComparison();
}
byId('reading-question-close').onclick = () => questionDialog.close();
byId('reading-question-remove').onclick = () => saveReadingQuestion(true);
byId('reading-question-form').onsubmit = event => {
  event.preventDefault();
  if (questionInput.value.trim()) saveReadingQuestion(false);
};

function taskSummary(brief, previous) {
  const task = byId('task');
  task.hidden = false;
  task.querySelector('h2').textContent = [brief.market, brief.product || '产品待确认'].filter(Boolean).join(' · ');
  const terms = byId('terms');
  terms.replaceChildren();
  for (const [field, value] of [['role', roles[brief.role]], ['sampleQty', brief.sampleQty && '打样 ' + brief.sampleQty + ' ' + brief.unit],
    ['batchQty', brief.batchQty && '首批 ' + brief.batchQty + ' ' + brief.unit]]) {
    if (value) element('span', value, terms).className = previous && previous[field] !== brief[field] ? 'changed' : '';
  }
}

function conditionChecks(item, brief) {
  const request = (brief.product || '') + ' ' + (brief.requirements || '');
  const evidence = [item.evidence, ...(item.evidence ? [] : [...item.products, ...item.processes])].filter(Boolean).join(' ');
  const criteria = [
    [/6061/i, /6061/i, '6061 铝材'],
    [/阳极氧化/, /阳极氧化|anodi[sz]/i, '阳极氧化'],
    [/成分报告/, /成分报告|composition test report/i, '面料成分报告'],
    [/纯棉/, /纯棉|100% cotton/i, '纯棉']
  ];
  const results = criteria.filter(([asked]) => asked.test(request)).map(([, proof, label]) =>
    ({label, supported:proof.test(evidence)}));
  const tolerance = request.match(/(?:±|\+\/-)\s*(\d+(?:\.\d+)?)\s*(毫米|mm)/i);
  if (tolerance) {
    const metric = t => t.toLowerCase().replace(/\s+/g, '').replaceAll('毫米','mm').replaceAll('+/-','±');
    results.push({label:'尺寸公差 ' + tolerance[0], supported:metric(evidence).includes(metric(tolerance[0]))});
  }
  return results;
}

function inquiryQuestion(item, brief, row) {
  const quantity = brief.batchQty ? brief.batchQty + ' ' + brief.unit : '本轮数量';
  if (row?.conflict) return '公开起订量为 ' + row.minimum + ' ' + brief.unit + '，能否按 ' + quantity + ' 安排小单试产？';
  const missing = conditionChecks(item, brief).filter(c => !c.supported);
  if (missing.length) return '能否满足' + missing.map(c => c.label).join('、') + '？请提供对应规格或检测记录。';
  if (item.sourceType === '供应商店铺页') return '请确认实际生产厂名称，能否提供本批次的打样和质检记录？';
  if (row?.minimum && brief.sampleQty) return '批量前能否先做 ' + brief.sampleQty + ' ' + brief.unit + '样品？样品费与周期是多少？';
  return '贵司能否按所需规格提供' + (row?.matchedProducts?.[0] || brief.product || item.products[0]) + '，并承接 ' + quantity + '？';
}

function readBrief() {
  const val = name => form.elements.namedItem(name).value.trim();
  return {
    product: val('product'), market: val('market'), role: val('role'),
    batchQty: Number(val('batchQty')) || null, unit: val('unit'), sampleQty: Number(val('sampleQty')) || null,
    batchDate: val('batchDate') || null, requirements: val('requirements'),
  };
}

function fillBrief(values) {
  for (const name of ['product','market','industry','role','batchQty','unit','sampleQty','batchDate','requirements']) {
    form.elements.namedItem(name).value = values[name] ?? '';
  }
}

function renderSources() {
  const clarify = byId('clarify');
  clarify.textContent = pendingQuestion;
  clarify.hidden = !pendingQuestion;
  const refs = byId('references');
  const list = refs.querySelector('div');
  list.replaceChildren();
  for (const ref of references) {
    sourceLink(list, ref.quote + ' — ' + ref.title, ref.url);
    element('p', '可向厂商核实：针对上述工艺，贵司可提供哪些样品或验收记录？', list);
  }
  refs.hidden = !list.childElementCount;
  const pages = byId('further-sources');
  const sources = pages.querySelector('div');
  sources.replaceChildren();
  for (const page of searchedPages) sourceLink(sources, page.title, page.url);
  pages.hidden = !sources.childElementCount;
  const market = byId('market-prices');
  const marketList = market.querySelector('div');
  marketList.replaceChildren();
  for (const price of marketPrices) renderPrice(marketList, [price], lastBrief, {market:true});
  market.hidden = !marketList.childElementCount;
  market.querySelector('summary').textContent = '同类批发参考价'
    + (marketPrices.length ? '（' + marketPrices.length + ' 条）' : '');
  market.open = marketPrices.length > 0 && !suggestions.some(row => row.unitPrices?.length);
}

function updateNavigation() {
  byId('previous-search').disabled = !searchRequest && steps.length < 2;
}

function rememberStep(previousBrief, replace = false) {
  const step = {readingRound, lastBrief, previousBrief, industry:byId('industry').value, records, suggestions, references,
    searchedPages, marketPrices, pendingQuestion, searchSnapshot, activeRequest, status:byId('status').textContent,
    decision:byId('decision').textContent, placeholder:byId('query').placeholder};
  if (replace) steps[steps.length - 1] = step;
  else steps.push(step);
  if (steps.length > 20) steps.shift();
  updateNavigation();
}

function finishSearch(request) {
  clearInterval(request.timer);
  request.controls.forEach(control => control.disabled = false);
  request.submit.textContent = 'AI 搜工厂';
  document.body.classList.remove('searching');
  searchRequest = null;
  updateNavigation();
}

function navigateSearch(home) {
  const inProgress = searchRequest;
  if (inProgress) {
    inProgress.controller.abort();
    finishSearch(inProgress);
  }
  revision++;
  if (home) steps.length = 0;
  else if (!inProgress) steps.pop();
  const step = steps.at(-1);
  const query = byId('query');
  query.value = '';
  byId('scenarios').querySelectorAll('button').forEach(button => button.setAttribute('aria-pressed', 'false'));
  if (step) {
    ({readingRound, lastBrief, records, suggestions, references, searchedPages, marketPrices, pendingQuestion, searchSnapshot, activeRequest} = step);
    fillBrief({...lastBrief, industry:step.industry});
    taskSummary(lastBrief, step.previousBrief);
    byId('decision').textContent = step.decision;
    byId('status').textContent = '已恢复上一轮 · ' + step.status;
    query.placeholder = step.placeholder;
  } else {
    readingRound = null; lastBrief = null;
    searchSnapshot = null;
    records = [...baseRecords];
    suggestions = [];
    references = [];
    searchedPages = [];
    marketPrices = [];
    pendingQuestion = '';
    activeRequest = '';
    form.reset();
    form.closest('details').open = false;
    byId('task').hidden = true;
    byId('status').textContent = '';
    query.placeholder = landingPlaceholder;
    document.body.classList.add('landing');
  }
  renderSources();
  render();
  if (location.hash) history.replaceState(history.state, '', location.pathname + location.search);
  updateNavigation();
  if (step) byId('task-title').focus({preventScroll:true});
  else query.focus({preventScroll:true});
  window.scrollTo({top:0, behavior:'instant'});
}

function currentLine(item) {
  const brief = readBrief();
  if (!brief.product) brief.product = item.products[0];
  if (!brief.unit) brief.unit = item.unit;
  return { id: item.id, brief, request: activeRequest, readingId: readingRound?.id };
}

function hasLine(line) {
  return cart.some(entry => entry.id === line.id && entry.readingId === line.readingId && entry.request === line.request &&
    JSON.stringify(entry.brief) === JSON.stringify(line.brief) && entry.kind === line.kind);
}

function saveCart() {
  try { localStorage.setItem(cartKey, JSON.stringify(cart)); }
  catch { byId('status').textContent = '浏览器未能保存清单，请在离开前下载。'; }
}

function selectLine(item, sample) {
  const line = currentLine(item);
  if (sample) { line.kind = '打样'; line.brief.sampleQty = sample; }
  const match = suggestions.find(row => row.id === item.id);
  if (!hasLine(line)) cart.push({...line, factory:item, unitPrices:match?.unitPrices, priceConflict:match?.conflict,
    question:inquiryQuestion(item, line.brief, match)});
  saveCart();
  render();
}

const costs = ['price', 'sample', 'tooling', 'freight', 'extra'];
const unitTypes = {件:'piece', 个:'piece', 片:'piece', 台:'unit', 套:'set', 块:'board'};
const priceUnits = {piece:'件', unit:'台', set:'套', board:'块'};

function money(currency, value, digits = 2) {
  return currency + ' ' + value.toLocaleString('zh-CN', {maximumFractionDigits:digits});
}

function formatRange(price, quantity = 1, digits = 6) {
  const low = money(price.currency, price.low * quantity, digits);
  return price.low === price.high ? low : low + '–' + money(price.currency, price.high * quantity, digits);
}

function matchingTier(price, brief) {
  return brief?.batchQty > 0 && price.minQty > 0 && unitTypes[brief.unit] === price.unit
    && brief.batchQty >= price.minQty && (price.maxQty == null || brief.batchQty <= price.maxQty);
}

function renderPrice(parent, prices, brief, {market = false, conflict = false, compact = false} = {}) {
  const options = (prices || []).filter(price => price && priceUnits[price.unit]
    && Number.isFinite(price.low) && Number.isFinite(price.high));
  if (!options.length) {
    element('p', '供应商单价待询', parent).className = 'signal';
    return;
  }
  const price = options.find(p => matchingTier(p, brief) && p.exactSpec)
    || options.find(p => matchingTier(p, brief)) || options[0];
  const applies = !market && !conflict && price.exactSpec && matchingTier(price, brief);
  const unit = matchingTier(price, brief) ? brief.unit : priceUnits[price.unit];
  const block = element('div', '', parent);
  block.className = 'unit-price';
  element('small', market ? '批发市场样本' : '供应商公开参考单价', block);
  element('strong', formatRange(price) + ' / ' + unit, block);
  const tier = price.minQty == null ? '数量档未公开' : price.maxQty === price.minQty ? price.minQty + ' ' + unit
    : price.maxQty == null ? price.minQty + ' ' + unit + '起' : price.minQty + '–' + price.maxQty + ' ' + unit;
  const context = [tier];
  if (price.orderMinimum) context.push('公开起订 ' + price.orderMinimum + ' ' + unit);
  if (!price.exactSpec || market) context.push('按原文规格参考');
  if (price.minQty && brief?.batchQty && !matchingTier(price, brief)) context.push('与本单数量档或单位不同');
  element('small', context.join(' · '), block);
  const subtotal = applies ? formatRange(price, brief.batchQty, 2) : null;
  if (subtotal && !compact) element('small', '参考货款 ' + subtotal + ' · 其他费用待询', block);
  if (!compact) {
    element('small', price.spec, block);
    const evidence = element('details', '', block);
    element('summary', '价格原文', evidence);
    element('blockquote', price.evidence, evidence);
  }
  sourceLink(block, '价格来源 ↗' + (price.checkedAt ? ' · ' + price.checkedAt + (price.recorded ? ' 收录' : ' 检索') : ''), price.url);
  return subtotal;
}

function quoteSummary(line, quote) {
  const {batch, total} = quoteAmounts(line, quote);
  return [batch != null ? '货款 ' + money(quote.currency, batch) : '货款待确认',
    total != null ? '同批总额 ' + money(quote.currency, total) : '总额待补齐费用',
    quote.days ? quote.days + ' 天交付' : '交期待确认'].join(' · ');
}

function quoteAmounts(line, quote) {
  const batch = Number.isFinite(quote.price) && line.brief.batchQty > 0 ? quote.price * line.brief.batchQty : null;
  const fees = [quote.sample, quote.tooling, quote.freight, quote.extra];
  const total = batch !== null && fees.every(Number.isFinite) ? fees.reduce((sum, fee) => sum + fee, batch) : null;
  return {batch, total};
}
function editQuote(line) {
  quoteLine = line;
  const history = line.quotes || [];
  const last = history[history.length - 1] || {};
  const form = byId('quote-form');
  for (const name of ['currency', ...costs, 'days', 'terms']) form.elements.namedItem(name).value = last[name] ?? '';
  byId('quote-context').textContent = (line.factory || baseRecords.find(r => r.id === line.id)).name + ' · 首批 ' + (line.brief.batchQty ?? '待定') + ' ' + line.brief.unit;
  const box = byId('quote-history').querySelector('div');
  box.replaceChildren();
  for (const q of history.slice().reverse()) element('p', q.date + ' · ' + quoteSummary(line,q) + ' · ' + q.terms, box);
  byId('quote-history').hidden = !history.length;
  byId('quote-dialog').showModal();
}

function showDetail(item) {
  detailItem = item;
  byId('detail-title').textContent = item.name;
  const body = byId('detail-body');
  body.replaceChildren();
  const list = element('dl', '', body);
  list.className = 'specs';
  const { brief } = currentLine(item);
  const match = suggestions.find(row => row.id === item.id);
  renderPrice(body, match?.unitPrices, brief, {conflict:match?.conflict || conditionChecks(item, brief).some(check => !check.supported)});
  element('p', inquiryQuestion(item, brief, match), body);
  for (const [label, value] of [
    ['合作方式', roles[item.role] + (item.sourceType === '供应商店铺页' ? '（店铺线索，生产方身份待核实）' : '')],
    ['来源类型', item.sourceType || '企业公开资料'], ['产品范围', item.products.join('、')], ['制造工艺', item.processes.join('、') || '待确认'],
    ['打样', brief.sampleQty ? '请厂商确认能否打样 ' + brief.sampleQty + ' ' + brief.unit + '，并报样品费和周期。' : '样品费用与周期待询'],
    ['首批', brief.batchQty ? '请厂商确认是否接受 ' + brief.batchQty + ' ' + brief.unit + '，并给出阶梯报价。' : '起订量和阶梯报价待询'],
    ['实际交付', '需核实具体型号、排期、包装和运输条件'], [item.evidence ? '检索日期' : '资料日期', item.sourceDate],
  ]) { element('dt', label, list); element('dd', value, list); }
  if (item.evidence) element('blockquote', item.evidence, body);
  if (item.minimumEvidence) element('p', '公开起订量依据：' + item.minimumEvidence, body);
  const endorsement = suggestions.find(row => row.id === item.id)?.recommendation;
  if (endorsement) sourceLink(body, '知乎 · ' + endorsement.target + '：' + endorsement.quote, endorsement.url);
  const source = element('a', item.source + ' ↗', body);
  source.href = item.sourceUrl; source.target = '_blank'; source.rel = 'noreferrer';
  const selected = hasLine(currentLine(item));
  byId('detail-add').disabled = selected;
  byId('detail-add').textContent = selected ? '已加入本次需求的询价清单' : '加入询价清单';
  byId('sample-order').value = brief.sampleQty || '';
  byId('detail').showModal();
}

function key(label) { return label.toLowerCase().replace(/\s/g, ''); }

function sourceLink(parent, title, url) {
  if (typeof url !== 'string' || !url.startsWith('https://')) return;
  const link = element('a', title, parent);
  link.href = url; link.target = '_blank'; link.rel = 'noreferrer';
}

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

function decisionNote(brief) {
  const listed = suggestions.filter(row => records.some(entry => entry.id === row.id));
  if (!listed.length) return '暂无证据充分的厂商，可补充规格再搜。';
  if (byId('cards').querySelector('.first-choice')) return '已找到有公开依据的优先询价对象。';
  if (byId('cards').querySelector('.inquiry-pick')) return '可先询问标记的厂商，再根据起订量、规格和报价决定。';
  if (!brief.product || !brief.batchQty || !brief.unit) {
    return '补充首批数量和单位后，就能核对厂商的起订条件。';
  }
  const held = listed.filter(row => row.firstChoice);
  if (held.length) return '有优先线索，但交期、样品费等仍缺公开依据，本轮先不指定首选。';
  if (!listed.some(row => row.minimum)) {
    return '本轮还没有可核对的公开起订量。询价时请确认起订量、打样费和交期。';
  }
  const eligible = listed.filter(row => row.minimum && !row.conflict);
  if (!eligible.length) {
    return '已公开起订量的候选都高于本轮批量。可询问是否接试产小单，或补充适合小批量的工艺条件。';
  }
  if (eligible.length > 1) {
    return '有 ' + eligible.length + ' 家候选都满足公开起订条件，本轮不强行指定唯一首选；建议对比后同时向 2–3 家询价。';
  }
  const only = records.find(entry => entry.id === eligible[0].id);
  if (only?.sourceType === '供应商店铺页') {
    return '唯一满足起订量的线索来自供应商店铺页，能力证据不足，暂不指定首选。';
  }
  return '现有候选的公开资料不足以确定唯一首选，建议先向候选厂商确认接单条件。';
}

function render() {
  const cards = byId('cards');
  cards.replaceChildren();
  const brief = readBrief();
  if (!suggestions.length) element('p', pendingQuestion ? '请在上方搜索框补充，我们会沿用本单继续查询。' : '本轮未找到有足够资料的厂商。', cards);
  for (const row of suggestions) {
    const item = records.find(entry => entry.id === row.id);
    if (!item) continue;
    const card = element('article', '', cards);
    card.className = 'card';
    card.dataset.capability = item.id;
    const checks = conditionChecks(item, brief);
    if (row.firstChoice && !checks.some(c => !c.supported)) {
      card.classList.add('first-choice');
      element('strong', 'AI 首选 · 建议先询价', card).className = 'pick';
      element('p', row.firstChoice, card);
    } else if (row.inquiryLead) {
      element('strong', 'AI 建议先询价', card).className = 'pick inquiry-pick';
      element('p', row.inquiryLead, card);
    }
    element('h3', item.name, card);
    element('p', roles[item.role] + ' · ' + (item.sourceType || item.industry), card).className = 'signal';
    renderPrice(card, row.unitPrices, brief, {conflict:row.conflict || checks.some(check => !check.supported)});
    const specs = element('dl', '', card);
    specs.className = 'card-specs';
    const products = item.products.join('、');
    const match = [...row.matchedProducts, ...row.matchedProcesses].join('、');
    for (const [label, value] of [
      ['公开产品', products],
      ['本单匹配', match !== products ? match : null],
      ['加工与服务', item.processes.join('、') || '以原文列明的能力为准'],
      ['公开起订量', item.moq ? item.moq + ' ' + item.unit : row.minimum ? row.minimum + ' ' + brief.unit : '待询'],
      ['打样周期', item.sampleDays ? item.sampleDays + ' 天（以本单答复为准）' : '待询'],
      ['公开产能', item.capacity],
    ]) {
      if (!value) continue;
      element('dt', label, specs);
      element('dd', value, specs);
    }
    for (const c of checks) element('p', c.label + (c.supported ? ' · 公开资料提及' : ' · 待厂商举证'), card);
    if (item.evidence) element('blockquote', item.evidence, card).className = 'card-evidence';
    sourceLink(card, (item.source || '公开资料') + ' ↗', item.sourceUrl);
    element('p', inquiryQuestion(item, brief, row), card).className = 'ask';
    if (row.gaps.length) element('p', row.gaps.join(' · '), card);
    if (row.recommendation) sourceLink(card, '有知乎经验可参考 · ' + row.recommendation.target, row.recommendation.url);
    if (row.conflict) element('strong', '当前批量与公开起订条件有冲突', card).className = 'flag';
    else if (row.minimum) element('p', '本轮批量达到公开起订门槛', card);
    const actions = element('div', '', card);
    actions.className = 'actions';
    element('button', '查看厂商详情', actions).addEventListener('click', () => showDetail(item));
    const selected = hasLine(currentLine(item));
    const add = element('button', selected ? '已加入询价清单' : '加入询价清单', actions);
    add.disabled = selected;
    add.addEventListener('click', () => selectLine(item));
  }
  paintReading();
  renderComparison();
}

function renderComparison() {
  const box = byId('comparison');
  document.body.classList.toggle('has-cart', cart.length > 0);
  box.replaceChildren();
  byId('download').disabled = !cart.length;
  const currentQuestions = Object.values(readingQuestions[readingRound?.id] || {});
  if (currentQuestions.length && !cart.some(line => line.readingId === readingRound.id)) {
    const draft = element('section', '', box);
    draft.className = 'pending-questions';
    element('h3', '本轮待询问题', draft);
    for (const saved of currentQuestions) {
      element('p', saved.question, draft);
      sourceLink(draft, saved.title, saved.url);
      element('button', '修改问题', draft).onclick = () => editReadingQuestion(readingRound.id, saved);
    }
    element('p', '选一家厂商加入清单，即可随询价单导出。', draft);
  }
  if (!cart.length) {
    if (!currentQuestions.length) element('p', '打开厂商详情，把想问价或打样的厂家加入这里。', box);
    return;
  }
  const table = element('table', '', box);
  table.className = 'price-comparison';
  table.setAttribute('aria-label', '首单采购费用对比');
  const header = element('tr', '', element('thead', '', table));
  for (const name of ['厂商及工艺', '生产需求', '样品 / 首批', '每单位价格', '首批货款',
    '打样费', '开模费', '运费', '其他与税费', '首单总额', '交期', '操作']) element('th', name, header);
  const body = element('tbody', '', table);
  for (const line of cart) {
    const item = line.factory || baseRecords.find(record => record.id === line.id);
    if (!item) continue;
    const row = body.insertRow();
    const latest = line.quotes?.[line.quotes.length - 1];
    for (const value of [item.name + ' · ' + (item.processes.join('、') || item.products[0]),
      (line.kind || '询价') + ' · ' + line.brief.product,
      (line.brief.sampleQty ?? '待定') + ' / ' + (line.brief.batchQty ?? '待定') + ' ' + line.brief.unit]) {
      element('td', value, row);
    }
    for (const saved of Object.values(readingQuestions[line.readingId] || {})) {
      element('p', saved.question, row.cells[1]);
      sourceLink(row.cells[1], saved.title, saved.url);
      element('button', '修改问题', row.cells[1]).onclick = () => editReadingQuestion(line.readingId, saved);
    }
    const unitPrice = element('td', '', row);
    let referenceSubtotal;
    if (Number.isFinite(latest?.price)) {
      element('strong', money(latest.currency, latest.price, 6) + ' / ' + line.brief.unit, unitPrice);
      element('small', '已登记报价', unitPrice);
    } else {
      referenceSubtotal = renderPrice(unitPrice, line.unitPrices, line.brief, {compact:true,
        conflict:line.priceConflict || conditionChecks(item, line.brief).some(check => !check.supported)});
    }
    const {batch, total} = quoteAmounts(line, latest || {});
    element('td', batch !== null ? money(latest.currency, batch) : referenceSubtotal ? '参考 ' + referenceSubtotal : '待询', row);
    for (const value of [latest?.sample, latest?.tooling, latest?.freight, latest?.extra, total]) {
      element('td', Number.isFinite(value) ? money(latest.currency, value) : '待询', row);
    }
    element('td', latest?.days ? latest.days + ' 天' : '待询', row);
    const actions = element('td', '', row);
    const contact = element('a', item.sourceType === '供应商店铺页' ? '查看店铺 ↗' : '查看来源 ↗', actions);
    if (item.sourceUrl?.startsWith('https://')) contact.href = item.sourceUrl;
    contact.target = '_blank'; contact.rel = 'noreferrer';
    element('button', latest ? '查看与更新报价' : '登记报价', actions).addEventListener('click', () => editQuote(line));
    element('button', '移除', actions).addEventListener('click', () => {
      cart = cart.filter(entry => entry !== line); saveCart(); render();
    });
  }
}

async function analyze(useAI) {
  const id = ++revision;
  const brief = readBrief();
  const previous = lastBrief;
  const industry = byId('industry').value;
  byId('results-title').textContent = '候选厂商';
  taskSummary(brief, previous);
  lastBrief = brief;
  beginReading(brief);
  searchSnapshot = null;
  pendingQuestion = '';
  references = [];
  searchedPages = [];
  marketPrices = [];
  renderSources();
  byId('query').placeholder = '继续调整数量或规格，也可以输入新的采购需求';
  byId('decision').textContent = '按简报筛选目录厂商';
  suggestions = analyzeRules(records, brief, industry);
  render();
  byId('status').textContent = '已按公开资料和合作方式筛选。';
  rememberStep(previous);
  if (!useAI || !suggestions.length) return;
  byId('status').textContent = '正在请求 DeepSeek 排序…';
  try {
    const response = await fetch('/api/v1/public/sourcing-assistant/analyze', {
      signal: AbortSignal.timeout(120000),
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
    byId('decision').textContent = decisionNote(brief);
    byId('status').textContent = 'DeepSeek 已根据目录调整候选顺序。';
  } catch {
    if (id === revision) byId('status').textContent = 'DeepSeek 暂不可用。当前结果来自公开目录规则，可继续选厂。';
  } finally {
    if (id === revision) rememberStep(previous, true);
  }
}

function useScenario(index) {
  const values = scenarios[index][1];
  const query = '面向' + values.market + '采购' + values.product + '，首批 ' + values.batchQty + ' ' + values.unit + (values.sampleQty ? '，先打样 ' + values.sampleQty + ' ' + values.unit : '') + '。' + values.requirements;
  byId('query').value = query;
  activeRequest = query;
  fillBrief(values);
  byId('scenarios').querySelectorAll('button').forEach((button, i) => button.setAttribute('aria-pressed', String(i === index)));
  void analyze(false);
}

function download() {
  const blocks = cart.map(({id, brief, request, factory, kind, question, readingId}) => {
    const item = factory || baseRecords.find(record => record.id === id);
    return [
    '需求类型：' + (kind || '询价'), '询价对象：' + item.name, '资料来源：' + item.sourceUrl, '产品：' + brief.product, '目标市场：' + (brief.market || '待定'),
    '企业原始需求：' + (request || brief.product), '首批：' + (brief.batchQty || '待询') + ' ' + brief.unit, '样机：' + (brief.sampleQty || '待询') + ' ' + brief.unit,
    '本厂待确认：' + (question || inquiryQuestion(item, brief)), '交付日期：' + (brief.batchDate || '待商议'), '规格与工艺：' + brief.requirements,
    ...Object.values(readingQuestions[readingId] || {}).map(q => '询价问题：' + q.question + '\r\n知乎出处：' + q.title + ' ' + q.url),
    '请分别确认起订量、样机费、模具费、批量单价、排期和交货条件。',
    ].join('\r\n');
  });
  const url = URL.createObjectURL(new Blob(['\ufeff' + blocks.join('\r\n\r\n')], { type: 'text/plain;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'OUTSEA-逐厂询价草稿.txt';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function searchDirectory(text) {
  const query = key(text);
  // Industrial PC makers are leads for branded PCs; the specific chassis still needs confirmation.
  const pcLead = /贴牌.{0,10}主机|迷你主机|工控机/.test(query);
  const evidence = item => item.products.filter(label => query.includes(key(label)));
  const rows = [];
  for (const item of records) {
    if (/贴牌|整机代工/.test(query) && item.role === 'distributor') continue;
    let products = evidence(item);
    if (!products.length && pcLead && item.role === 'oem' && item.products.includes('工业电脑')) products = ['工业电脑'];
    if (!products.length) continue;
    rows.push({id:item.id, matchedProducts:products, matchedProcesses:item.processes.filter(p => query.includes(key(p))),
      gaps:[pcLead ? '具体主机型号和贴牌方案待确认' : '具体规格待确认', '接单数量、费用与排期待询']});
  }
  const quantity = pattern => {
    const match = query.match(pattern);
    if (!match || Number(match[1]) < 1 || Number(match[1]) > 10000000) return null;
    return {value:Number(match[1]), unit:match[2]};
  };
  const batch = quantity(/(?:首批|首单|量产)(?:计划|数量|订购|生产|做|要|为|约|共|订|量)*[:：]?(\d+)\s*(台|件|套|片|个)/);
  const sample = quantity(/(?:打样|样机|样品|先做|试做)(?:数量|约|做|为)*[:：]?(\d+)\s*(台|件|套|片|个)/)
    || quantity(/(\d+)\s*(台|件|套|片|个)(?:样机|样品)/);
  const rolesFound = new Set(rows.map(row => records.find(r => r.id === row.id).role));
  const brief = {product:pcLead ? (query.includes('迷你') ? '迷你主机' : '贴牌主机') : rows[0]?.matchedProducts[0] || '',
    market:text.match(/德国|法国|英国|日本|美国|新加坡/)?.[0] || '', requirements:text,
    role:rolesFound.size === 1 ? rolesFound.values().next().value : '',
    batchQty:batch?.value, sampleQty:sample?.value, unit:batch?.unit || sample?.unit || ''};
  return {brief, candidates:rows};
}

async function searchFactories() {
  const text = byId('query').value.trim();
  if (!text || searchRequest) return;
  reveal();
  const previous = lastBrief;
  const priorRows = steps.at(-1)?.suggestions || suggestions;
  const priorRecords = steps.at(-1)?.records || records;
  const oldPick = byId('cards').querySelector('.first-choice')?.dataset.capability;
  const submit = byId('search').querySelector('button');
  const controls = [...document.querySelectorAll('#query,#brief input,#brief select,#brief textarea,#brief button,#scenarios button'), submit];
  controls.forEach(control => control.disabled = true);
  const started = Date.now();
  submit.textContent = '检索中…';
  document.body.classList.add('searching');
  byId('task').hidden = true;
  const timer = setInterval(() => { submit.textContent = '检索中 · ' + Math.floor((Date.now()-started)/1000) + ' 秒'; }, 1000);
  const request = {controller:new AbortController(), controls, submit, timer};
  searchRequest = request;
  updateNavigation();
  const question = pendingQuestion;
  const id = ++revision;
  const status = byId('status');
  status.textContent = '已收到采购需求，正在查询工厂资料…';
  byId('clarify').hidden = true;
  byId('references').hidden = true;
  byId('further-sources').hidden = true;
  byId('market-prices').hidden = true;
  suggestions = [];
  readingRound = null;
  paintReading();
  byId('cards').replaceChildren();
  byId('results-title').textContent = '候选厂商';
  await directoryReady;
  if (searchRequest !== request) return;
  let result;
  let note;
  try {
    const response = await fetch('/api/v1/public/sourcing-assistant/search', {
      signal:AbortSignal.any([request.controller.signal, AbortSignal.timeout(120000)]),
      method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({text, previous, previousQuestion:question, previousSearch:searchSnapshot}),
    });
    if (response.status === 429) note = 'AI 调用繁忙';
    const body = await response.json();
    if (body.code === 0 && body.data?.mode === 'deepseek') result = body.data;
    else if (body.data?.mode === 'unconfigured') note = '此服务尚未配置模型';
  } catch { /* The local catalog also works when the API cannot be reached. */ }
  if (searchRequest !== request) return;
  finishSearch(request);
  if (id !== revision) return;
  const live = Boolean(result);
  records = [...baseRecords, ...(result?.discovered || [])];
  result = result || searchDirectory(previous && /^(首批|改成|改为|数量)/.test(text) ? previous.product + ' ' + previous.market + ' 打样' + (previous.sampleQty || '') + previous.unit + ' ' + text : text);
  fillBrief(result.brief);
  activeRequest = text; lastBrief = result.brief;
  beginReading(result.brief);
  searchSnapshot = typeof result.searchSnapshot === 'string' ? result.searchSnapshot : null;
  pendingQuestion = result.question || '';
  references = result.references || [];
  searchedPages = result.searchedPages || [];
  marketPrices = result.marketPrices || [];
  byId('query').placeholder = pendingQuestion || '继续调整数量或规格，也可以输入新的采购需求';
  byId('query').value = live ? '' : text;
  suggestions = result.candidates.filter(row => records.some(item => row.id === item.id));
  const onlyQuantity = previous && /^(只)?(把)?(首批|首单|批量|数量|改[成为到]|降[至到])/.test(text)
    && result.brief.product === previous.product && result.brief.market === previous.market
    && result.brief.unit === previous.unit && result.brief.batchQty !== previous.batchQty;
  if (onlyQuantity) {
    const urls = new Set(suggestions.map(r => records.find(f => f.id === r.id)?.sourceUrl));
    for (const old of priorRows) {
      const factory = priorRecords.find(f => f.id === old.id);
      if (!factory || urls.has(factory.sourceUrl) || suggestions.some(r => r.id === old.id)) continue;
      if (!records.some(f => f.id === factory.id)) records.push(factory);
      const conflict = !!old.minimum && result.brief.batchQty < old.minimum;
      suggestions.push({...old, firstChoice:null, inquiryLead:null, conflict, gaps:[conflict ? '本轮数量低于已知起订量' :
        '上轮候选，本轮未重新检出；请确认能否承接新数量']});
      urls.add(factory.sourceUrl);
    }
  }
  renderSources();
  render();
  const brief = result.brief;
  taskSummary(brief, previous);
  const lost = oldPick && suggestions.find(row => row.id === oldPick && row.conflict);
  byId('decision').textContent = lost ? '上轮首选已撤下：本轮批量低于其公开起订量。' : decisionNote(brief);
  const summary = [brief.market, brief.sampleQty && '打样 ' + brief.sampleQty + ' ' + brief.unit,
    brief.batchQty && '首批 ' + brief.batchQty + ' ' + brief.unit].filter(Boolean).join(' · ');
  const sourceStatus = result.evidenceReused ? '已沿用上轮资料，按新数量重新核对' :
    live ? 'DeepSeek 已分析' : (note || 'AI 暂不可用') + '，已用目录关键词匹配';
  status.textContent = sourceStatus +
    ' · ' + suggestions.length + ' 家线索' + (summary ? ' · ' + summary : '') + '。';
  if (result.sources && !result.evidenceReused) {
    status.textContent += result.sources.web === 'unavailable' ? ' 全网检索暂不可用。' : ' 已检索公开网页。';
    if (result.sources.assessment === 'unavailable') status.textContent += ' 本轮新增线索未完成核实。';
  }
  rememberStep(previous);
}

async function start() {
  try {
    const bundled = document.getElementById('factory-catalog');
    if (bundled) {
      records = JSON.parse(bundled.textContent).capabilities;
    } else {
      const response = await fetch('./factory-directory.json', {signal:AbortSignal.timeout(8000)});
      if (!response.ok) throw new Error('directory');
      records = (await response.json()).capabilities;
    }
    baseRecords = [...records];
    for (const [id, name] of Object.entries(roles)) element('option', name, byId('role')).value = id;
    for (const industry of new Set(records.map(item => item.industry))) element('option', industry, byId('industry'));
    scenarios.forEach(([name], index) => {
      const button = element('button', name, byId('scenarios'));
      button.addEventListener('click', () => { if (!searchRequest) useScenario(index); });
    });
    try {
      const saved = JSON.parse(localStorage.getItem(cartKey) || '[]');
      if (Array.isArray(saved)) cart = saved.filter(line => line && typeof line.brief?.product === 'string' &&
        (records.some(r => r.id === line.id) || (line.factory?.sourceUrl?.startsWith('https://') && Array.isArray(line.factory.products) && Array.isArray(line.factory.processes))));
    } catch { cart = []; }
    suggestions = records.map(item => ({id:item.id, matchedProducts:item.products, matchedProcesses:[], gaps:[]}));
    if (searchRequest) renderComparison();
    else render();
    if (location.hash === '#basket') { reveal(); byId('basket').scrollIntoView(); }
  } catch { byId('status').textContent = '厂商目录暂未加载，请从站点打开此演示并刷新。'; }

}

form.addEventListener('submit', event => { event.preventDefault(); if (!searchRequest && records.length) { activeRequest = ''; void analyze(true); } });
form.addEventListener('input', () => {
  revision += 1;
  activeRequest = '';
  searchSnapshot = null;
  byId('task').hidden = true;
  for (const section of ['references','further-sources','clarify','market-prices']) byId(section).hidden = true;
  suggestions = [];
  readingRound = null;
  paintReading();
  byId('cards').replaceChildren();
  paintReading();
  renderComparison();
  byId('status').textContent = '需求已调整，请重新分析。';
});
byId('download').addEventListener('click', download);
byId('quote-close').addEventListener('click', () => byId('quote-dialog').close());
byId('quote-form').addEventListener('submit', event => {
  event.preventDefault();
  const fields = new FormData(event.target);
  const quote = {currency:fields.get('currency').toUpperCase(), terms:fields.get('terms').trim(),
    date:new Date().toISOString().slice(0,10)};
  for (const key of [...costs,'days']) quote[key] = fields.get(key) === '' ? null : Number(fields.get(key));
  (quoteLine.quotes ||= []).push(quote); saveCart(); byId('quote-dialog').close(); renderComparison();
});
document.querySelector('a[href="#basket"]').addEventListener('click', reveal);
byId('previous-search').addEventListener('click', () => navigateSearch(false));
byId('search-home').addEventListener('click', () => navigateSearch(true));
byId('query').addEventListener('keydown', event => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {event.preventDefault(); byId('search').requestSubmit();}
});
byId('search').addEventListener('submit', event => { event.preventDefault(); void searchFactories(); });
byId('query').addEventListener('input', () => {
  revision++;
  byId('status').textContent = '输入后点击「AI 搜工厂」更新结果。';
});
byId('detail-close').addEventListener('click', () => byId('detail').close());
byId('detail-add').addEventListener('click', () => { selectLine(detailItem); byId('detail').close(); });
byId('sample-add').addEventListener('click', () => {
  const qty = byId('sample-order');
  qty.required = true;
  if (!qty.reportValidity()) return;
  selectLine(detailItem, Number(qty.value)); byId('detail').close();
});
const directoryReady = start();
