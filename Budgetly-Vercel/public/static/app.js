"use strict";
const $ = (s, root = document) => root.querySelector(s);
const categories = JSON.parse($("#category-data").textContent);
const colors = ["#287b62","#d2a751","#779b94","#b9c8a2","#e4a279","#8e99b4","#ab86a1","#607b87","#aab3a9"];
const fmt = new Intl.NumberFormat("en-IN", { style:"currency", currency:"INR", maximumFractionDigits:2 });
const money = n => fmt.format((n || 0) / 100);
const compact = n => new Intl.NumberFormat("en-IN", {notation:"compact",maximumFractionDigits:1}).format(n/100);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const dayString = d => [d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-");
const today = dayString(new Date());
const prettyDate = d => d ? new Date(d+"T00:00:00").toLocaleDateString("en-IN",{day:"numeric",month:"short",year:"numeric"}) : "No deadline";
const prettyMonth = m => new Date(m+"-01T00:00:00").toLocaleDateString("en-IN",{month:"short",year:"numeric"});
const currentMonth = today.slice(0,7);
const views = {
 overview:["Overview","Financial overview","Track your money and make room for your goals."],
 transactions:["Transactions","Transactions","Manage and explore your income and expenses."],
 budgets:["Budgets","Monthly budgets","Set category limits and see how much you have left."],
 goals:["Savings goals","Savings goals","Track your progress toward the things that matter."],
 recurring:["Recurring","Recurring transactions","Manage scheduled incomes and bills, then post due entries."],
 reports:["Analytics","Financial analytics","Compare spending, inspect trends and evaluate forecast models."],
 data:["Import & backup","Import & backup","Bring in transaction records and protect your local data."]
};
const state = {view:"overview", month:currentMonth, data:null, query:"", kind:"all", period:"month", selectedDay:today, category:"all"};
let submitEditor = null, confirmAction = null, notificationTimer, requestId = 0;
$("#month").value = state.month;
function notify(message,error=false) {
  const el=$("#notification"); el.textContent=message; el.hidden=false;
  el.classList.toggle("error",error); clearTimeout(notificationTimer);
  notificationTimer=setTimeout(()=>{el.hidden=true;},6000);
}
const isPublicDemo=document.body.dataset.publicDemo==="true";
const DEMO_KEY="budgetly-demo-v1";
let demoSnapshot=null, demoQueue=Promise.resolve();
try{if(isPublicDemo)demoSnapshot=sessionStorage.getItem(DEMO_KEY);}catch(_){}
function demoRequest(path,method="GET",body){
 const run=async()=>{
  const res=await fetch("/demo-api",{method:"POST",headers:{"Content-Type":"application/json","Accept":"application/json"},
    body:JSON.stringify({path,method,body,snapshot:path==="/api/reset-demo"?null:demoSnapshot})});
  const data=await res.json().catch(()=>({error:"Unexpected demo server response."}));
  if(!res.ok)throw new Error(data.error||"Demo request failed. Try again.");
  if(typeof data.snapshot!=="string")throw new Error("Missing demo state.");
  demoSnapshot=data.snapshot;
  try{sessionStorage.setItem(DEMO_KEY,demoSnapshot);}catch(_){}
  return data;
 };
 const task=demoQueue.then(run);demoQueue=task.catch(()=>{});return task;
}
async function api(path, method="GET", body) {
  if(isPublicDemo)return (await demoRequest(path,method,body)).data;
  const opts={method,headers:{"Accept":"application/json"}};
  if(body!==undefined){opts.headers["Content-Type"]="application/json";opts.body=JSON.stringify(body);}
  const res=await fetch(path,opts);
  const data=await res.json().catch(()=>({error:"Unexpected server response."}));
  if(!res.ok) throw new Error(data.error||"Request failed. Try again.");
  return data;
}
function updateChrome(){
  const [crumb,title,subtitle]=views[state.view];
  $("#crumb").textContent=crumb; $("#page-title").textContent=title; $("#page-subtitle").textContent=subtitle;
  document.querySelectorAll(".nav-link").forEach(b=>{
    b.classList.toggle("active",b.dataset.view===state.view);
    if(b.dataset.view===state.view)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");
  });
  $("#export-top").href="/api/export?month="+encodeURIComponent(state.month);
  $("#demo-banner").hidden=!(state.view==="overview"&&state.data?.can_seed);
}
async function refresh(){
  const id=++requestId, month=state.month;
  try {
    const data=await api("/api/dashboard?month="+encodeURIComponent(month));
    if(id!==requestId)return;
    state.data=data;render();
  }catch(e){if(id!==requestId)return;$("#content").innerHTML='<div class="empty"><strong>Could not load your workspace.</strong>'+esc(e.message)+' <button class="link-button" data-action="retry">Try again</button></div>';notify(e.message,true);}
}
function navigate(view){
  if(!views[view])view="overview";
  state.view=view;location.hash=view;updateChrome();render();
}
function switchMonth(month){
  if(!/^\d{4}-\d{2}$/.test(month)){ $("#month").value=state.month;return; }
  state.month=month;$("#month").value=month;state.selectedDay=month===currentMonth?today:month+"-01";updateChrome();
  state.data=null;render();return refresh();
}
function empty(title,detail){return '<div class="empty"><strong>'+esc(title)+'</strong>'+esc(detail)+'</div>';}
function panel(title,subtitle,body,action=""){
  return '<section class="panel"><div class="panel-head"><div><h2>'+esc(title)+'</h2><p class="subtle">'+esc(subtitle)+'</p></div>'+action+'</div>'+body+'</section>';
}
function statistic(title, value, foot, icon, cls=""){
  return '<article class="stat '+cls+'"><div class="stat-top">'+esc(title)+'<span class="stat-icon" aria-hidden="true">'+icon+'</span></div><div class="stat-value">'+esc(value)+'</div><div class="stat-foot">'+esc(foot)+'</div></article>';
}
function statGrid(s){
 const rate=s.income>0 ? (s.balance/s.income*100).toFixed(1)+"%" : (s.expenses===0 ? "0.0%" : "—");
 return '<div class="stat-grid">'+statistic("Total income",money(s.income),"Recorded income · "+prettyMonth(state.month),"↙")+statistic("Total expenses",money(s.expenses),"Recorded spending · "+prettyMonth(state.month),"↗","expense")+statistic("Net balance",money(s.balance),"Income minus expenses","≈","balance")+statistic("Savings rate",rate,s.income>0?"Net balance / income":"Add income to calculate","%")+'</div>';
}
function trendChart(trend){
  if(!trend.some(t=>t.income||t.expenses))return empty("No cash flow to visualize","Add transactions to see your six-month trend.");
  const raw=Math.max(...trend.flatMap(t=>[t.income,t.expenses]),1);
  const power=10**Math.floor(Math.log10(raw/4)); const max=Math.ceil(raw/(4*power))*4*power;
  const labs=[1,.75,.5,.25,0].map(a=>'<span>'+esc("₹"+compact(max*a))+'</span>').join("");
  const bars=trend.map(t=>'<div class="bar-group" aria-label="'+esc(prettyMonth(t.month)+", income "+money(t.income)+", expenses "+money(t.expenses))+'"><div class="bar" title="'+esc("Income: "+money(t.income))+'" style="height:'+t.income/max*100+'%"></div><div class="bar expense" title="'+esc("Expenses: "+money(t.expenses))+'" style="height:'+t.expenses/max*100+'%"></div></div>').join("");
  const labels=trend.map(t=>'<span>'+esc(prettyMonth(t.month).split(" ")[0])+'</span>').join("");
  return '<div class="chart-legend"><span><i class="dot"></i>Income</span><span><i class="dot expense"></i>Expenses</span></div><div class="chart" role="img" aria-label="Six-month income and expense bar chart"><div class="y-labels">'+labs+'</div><div class="bars-area"><div class="bars">'+bars+'</div><div class="x-labels">'+labels+'</div></div></div>';
}
function categoryChart(data){
  const values=Object.entries(data.categories).filter(x=>x[1]>0).sort((a,b)=>b[1]-a[1]);
  if(!values.length)return empty("No spending yet","Your expense breakdown will appear here.");
  const total=values.reduce((a,x)=>a+x[1],0);let angle=0;
  const gradient=values.map(([name,n],i)=>{let start=angle;angle+=n/total*100;return colors[i%colors.length]+" "+start+"% "+angle+"%";}).join(",");
  const list=values.map(([c,n],i)=>'<div class="category-row"><i class="dot" style="background:'+colors[i%colors.length]+'"></i><span>'+esc(c)+'</span><strong title="'+esc(money(n))+'">'+Math.round(n/total*100)+'%</strong></div>').join("");
  return '<div class="donut-layout"><div class="donut" style="background:conic-gradient('+gradient+')" role="img" aria-label="Spending by category"><div class="donut-center"><strong title="'+esc(money(total))+'">'+esc("₹"+compact(total))+'</strong><span>Total spent</span></div></div><div class="category-list">'+list+'</div></div>';
}
function transactionTable(rows,actions=true){
  if(!rows.length)return empty("No transactions to display","Add an entry or adjust the selected filters.");
  return '<div class="table-wrap"><table class="table"><thead><tr><th>Description</th><th>Date</th><th>Category</th><th class="right">Amount</th>'+(actions?'<th class="right">Actions</th>':'')+'</tr></thead><tbody>'+rows.map(t=>'<tr><td class="tx-title">'+esc(t.title)+'</td><td class="tx-date">'+esc(prettyDate(t.day))+'</td><td><span class="pill">'+esc(t.category)+'</span></td><td class="right amount '+(t.kind==="income"?"positive":"negative")+'">'+(t.kind==="income"?"+":"−")+esc(money(t.amount))+'</td>'+(actions?'<td><div class="actions"><button class="icon-btn" data-action="edit-tx" data-id="'+t.id+'" aria-label="Edit '+esc(t.title)+'">Edit</button><button class="icon-btn delete" data-action="delete-tx" data-id="'+t.id+'" aria-label="Delete '+esc(t.title)+'">Delete</button></div></td>':'')+'</tr>').join("")+'</tbody></table></div>';
}
function progress(amount,target){
 const ratio=target>0?100*amount/target:0;
 return '<div class="progress-track" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="'+Math.min(100,Math.round(ratio))+'" aria-label="'+Math.round(ratio)+' percent used"><div class="progress-fill '+(ratio>100?"over":ratio>=80?"warning":"")+'" style="width:'+Math.max(0,Math.min(100,ratio))+'%"></div></div>';
}
function budgetOverview(budgets){
 if(!budgets.length)return empty("No limits set","Create a monthly budget to track spending.");
 return '<div class="budget-stack">'+budgets.slice(0,4).map(b=>'<div class="budget-row"><div class="between"><strong>'+esc(b.category)+'</strong><span class="muted">'+esc(money(b.spent))+' / '+esc(money(b.limit))+'</span></div>'+progress(b.spent,b.limit)+'<div class="muted">'+(b.spent>b.limit?esc(money(b.spent-b.limit))+" over budget":esc(money(b.limit-b.spent))+" remaining")+'</div></div>').join("")+'</div>';
}
function overview(d){
 return statGrid(d.summary)+insightStrip(d)+'<div class="dashboard-grid">'+panel("Cash flow","Income and expenses over the last six months",trendChart(d.trend))+panel("Spending breakdown",prettyMonth(d.month),categoryChart(d))+'</div><div class="dashboard-grid">'+panel("Recent transactions","Latest entries for "+prettyMonth(d.month),transactionTable(d.transactions.slice(0,5),false),'<button class="link-button" data-view="transactions">View all →</button>')+panel("Budget status","Your category limits this month",budgetOverview(d.budgets),'<button class="link-button" data-view="budgets">Manage →</button>')+'</div>';
}
function options(values,selected){return values.map(v=>'<option value="'+esc(v)+'" '+(v===selected?"selected":"")+'>'+esc(v)+'</option>').join("");}
function getFiltered(){
 const {kind,category,query,period,selectedDay}=state;
 let rows=state.data.transactions.filter(t=>(kind==="all"||t.kind===kind)&&(category==="all"||t.category===category)&&(!query||[t.title,t.category].some(v=>v.toLowerCase().includes(query.toLowerCase()))));
 if(period==="day")rows=rows.filter(t=>t.day===selectedDay);
 if(period==="week"){
   const end=new Date(selectedDay+"T00:00:00"); const start=new Date(end);start.setDate(start.getDate()-6);
   rows=rows.filter(t=>t.day>=dayString(start)&&t.day<=selectedDay);
 }
 return rows;
}
function filteredSummary(rows){
 let income=0,expenses=0;
 rows.forEach(t=>{if(t.kind==="income")income+=t.amount;else expenses+=t.amount;});
 return '<div class="summary-inline"><span>'+rows.length+' records</span><span>Income <strong>'+esc(money(income))+'</strong></span><span>Expenses <strong>'+esc(money(expenses))+'</strong></span><span>Balance <strong>'+esc(money(income-expenses))+'</strong></span></div>'+transactionTable(rows);
}
function transactions(){
 return '<section class="panel"><div class="panel-head"><div><h2>All transactions</h2><p class="subtle">Filter records within '+esc(prettyMonth(state.month))+'.</p></div></div><div class="toolbar"><div class="field search-field"><label for="search">Search</label><input id="search" placeholder="Search description or category" value="'+esc(state.query)+'"></div><div class="field"><label for="filter-kind">Type</label><select id="filter-kind"><option value="all">All types</option><option value="income" '+(state.kind==="income"?"selected":"")+'>Income</option><option value="expense" '+(state.kind==="expense"?"selected":"")+'>Expense</option></select></div><div class="field"><label for="filter-category">Category</label><select id="filter-category"><option value="all">All categories</option>'+options([...categories.expense,...categories.income],state.category)+'</select></div><div class="field"><label for="period">Range</label><select id="period"><option value="month">Monthly</option><option value="week" '+(state.period==="week"?"selected":"")+'>7 days ending on</option><option value="day" '+(state.period==="day"?"selected":"")+'>Daily</option></select></div><div class="field" '+(state.period==="month"?"hidden":"")+'><label for="filter-day">Date</label><input type="date" id="filter-day" min="'+state.month+'-01" max="'+state.month+'-'+new Date(Number(state.month.slice(0,4)),Number(state.month.slice(5,7)),0).getDate()+'" value="'+esc(state.selectedDay)+'"></div></div><div id="filtered-results">'+filteredSummary(getFiltered())+'</div></section>';
}
function budgets(d){
 const totalLimit=d.budgets.reduce((sum,b)=>sum+b.limit,0), totalSpent=d.budgets.reduce((sum,b)=>sum+b.spent,0);
 let grid=d.budgets.map(b=>'<article class="panel budget-card"><div class="between"><h3>'+esc(b.category)+'</h3><span class="status '+(b.spent>b.limit?"warn":"")+'">'+(b.spent>b.limit?"Over budget":b.spent>=b.limit*.8?"Near limit":"On track")+'</span></div><div class="goal-amount">'+esc(money(b.spent))+'</div><div class="muted">of '+esc(money(b.limit))+' budget</div>'+progress(b.spent,b.limit)+'<div class="between muted"><span>'+esc(money(Math.abs(b.limit-b.spent)))+(b.spent>b.limit?" over":" remaining")+'</span><span>'+Math.round(b.spent/b.limit*100)+'%</span></div><div class="actions"><button class="icon-btn" data-action="edit-budget" data-category="'+esc(b.category)+'">Edit</button><button class="icon-btn delete" data-action="delete-budget" data-category="'+esc(b.category)+'">Delete</button></div></article>').join("");
 return '<div class="stat-grid">'+statistic("Total budget",money(totalLimit),"Across planned categories","◫")+statistic("Planned spending",money(totalSpent),"Within budgeted categories","↗","expense")+statistic("Unallocated expenses",money(d.summary.expenses-totalSpent),"Spending without a limit","≈")+statistic("Budget remaining",money(totalLimit-totalSpent),"Net across category limits","↙","balance")+'</div><div class="panel-head"><div><h2>Category limits</h2><p class="subtle">Limits are specific to '+esc(prettyMonth(d.month))+'.</p></div><button class="button primary" data-action="new-budget">＋ Set budget</button></div>'+(grid?'<div class="card-grid">'+grid+'</div>':empty("Set your first budget","Choose a category and monthly spending limit."));
}
function goals(d){
 const target=d.goals.reduce((s,g)=>s+g.target,0),saved=d.goals.reduce((s,g)=>s+g.saved,0);
 const grid=d.goals.map(g=>'<article class="panel budget-card"><div class="between"><span class="goal-name">'+esc(g.name)+'</span><span class="status">'+(g.saved>=g.target?"Completed":"In progress")+'</span></div><div class="muted">'+esc(prettyDate(g.deadline))+'</div><div class="goal-amount">'+esc(money(g.saved))+'</div><div class="muted">of '+esc(money(g.target))+' target</div>'+progress(g.saved,g.target)+'<div class="muted">'+Math.round(g.saved/g.target*100)+'% saved · '+esc(money(Math.max(g.target-g.saved,0)))+' to go</div><div class="actions"><button class="icon-btn" data-action="edit-goal" data-id="'+g.id+'">Update</button><button class="icon-btn delete" data-action="delete-goal" data-id="'+g.id+'">Delete</button></div></article>').join("");
 return '<div class="stat-grid">'+statistic("Total goal target",money(target),"Across all goals","◎")+statistic("Saved toward goals",money(saved),"Manually recorded progress","↙","balance")+statistic("Remaining",money(d.goals.reduce((s,g)=>s+Math.max(g.target-g.saved,0),0)),"Until all goals are met","≈")+statistic("Goals achieved",String(d.goals.filter(g=>g.saved>=g.target).length),d.goals.length+" total goals","✓")+'</div><div class="panel-head"><div><h2>Your goals</h2><p class="subtle">Savings are tracked separately; updating a goal does not create a transaction.</p></div><button class="button primary" data-action="new-goal">＋ Add goal</button></div>'+(grid?'<div class="card-grid">'+grid+'</div>':empty("No savings goals yet","Add a target and start tracking your progress."));
}
function reports(d){
 const forecast=forecastPanel(d.advanced_forecast);
 const breakdown=Object.entries(d.categories).filter(x=>x[1]>0).sort((a,b)=>b[1]-a[1]);
 const rows=breakdown.length?'<div class="table-wrap"><table class="table"><thead><tr><th>Category</th><th class="right">Spent</th><th class="right">Share</th></tr></thead><tbody>'+breakdown.map(([c,n])=>'<tr><td>'+esc(c)+'</td><td class="right">'+esc(money(n))+'</td><td class="right">'+Math.round(n/d.summary.expenses*100)+'%</td></tr>').join("")+'</tbody></table></div>':empty("No category data","Add expenses for a detailed report.");
 const trend='<div class="table-wrap"><table class="table"><thead><tr><th>Month</th><th class="right">Income</th><th class="right">Expenses</th><th class="right">Balance</th></tr></thead><tbody>'+d.trend.map(t=>'<tr><td>'+esc(prettyMonth(t.month))+(t.count===0?' <span class="muted">(no records)</span>':'')+'</td><td class="right">'+esc(money(t.income))+'</td><td class="right">'+esc(money(t.expenses))+'</td><td class="right">'+esc(money(t.balance))+'</td></tr>').join("")+'</tbody></table></div>';
 return statGrid(d.summary)+'<div class="dashboard-grid">'+panel("Cash flow","Six-month trend",trendChart(d.trend))+panel("Spending forecast","Model comparison & chronological validation",forecast)+'</div><div class="dashboard-grid">'+panel("Monthly cash flow detail","Recorded totals for each month",trend)+panel("Expense categories",prettyMonth(state.month),rows)+'</div>'+comparisonPanel(d);
}
function render(){
 updateChrome();
 if(!state.data){$("#content").innerHTML='<div class="empty">Loading your workspace…</div>';return;}
 const renderers={overview,transactions,budgets,goals,reports,recurring,data:dataTools};
 $("#content").innerHTML=renderers[state.view](state.data);
}
function field(label,id,html){return '<div class="field"><label for="'+id+'">'+esc(label)+'</label>'+html+'</div>';}
function textInput(id,value="",placeholder=""){return '<input id="'+id+'" name="'+id+'" required maxlength="100" value="'+esc(value)+'" placeholder="'+esc(placeholder)+'">';}
function numberInput(id,value="",min="0.01"){return '<input id="'+id+'" name="'+id+'" type="number" min="'+min+'" max="1000000000" step="0.01" required value="'+esc(value)+'" placeholder="0.00">';}
function dateInput(id,value="",required=true){return '<input id="'+id+'" name="'+id+'" type="date" value="'+esc(value)+'" '+(required?"required":"")+'>';}
function showEditor(title,subtitle,fields,handler){
 $("#editor-title").textContent=title;$("#editor-subtitle").textContent=subtitle;$("#form-fields").innerHTML=fields;$("#form-error").hidden=true;
 submitEditor=handler;$("#save-dialog").disabled=false;$("#editor").showModal();
}
function editTransaction(t){
 const kind=t?.kind||"expense", day=t?.day||(state.month===currentMonth?today:state.month+"-01");
 const fields=field("Description","title",textInput("title",t?.title,"e.g. Weekly groceries"))+
 '<div class="form-row">'+field("Type","kind",'<select id="kind" name="kind"><option value="expense" '+(kind==="expense"?"selected":"")+'>Expense</option><option value="income" '+(kind==="income"?"selected":"")+'>Income</option></select>')+
 field("Amount (₹)","amount",numberInput("amount",t?t.amount/100:""))+'</div>'+
 field("Category","category",'<select id="category" name="category"><option value="Auto">Auto · learns from your choices</option>'+options(categories[kind],t?.category)+'</select>')+
 field("Date","day",dateInput("day",day));
 showEditor(t?"Edit transaction":"Add transaction","Choose Auto or select a category to remember that description for next time.",fields,async data=>{
  await api("/api/transactions"+(t?"/"+t.id:""),t?"PUT":"POST",data);
  return {message:t?"Transaction updated.":"Transaction added.",month:data.day.slice(0,7)};
 });
 $("#kind").addEventListener("change",e=>{$("#category").innerHTML='<option value="Auto">Auto · learns from your choices</option>'+options(categories[e.target.value]);});
}
function editBudget(b){
 const fields=field("Category","category",'<select id="category" name="category">'+options(categories.expense,b?.category)+'</select>')+
 field("Monthly limit (₹)","amount",numberInput("amount",b?b.limit/100:""));
 showEditor(b?"Edit budget":"Set a budget","Set a spending limit for "+prettyMonth(state.month)+".",fields,async data=>{
   if(b)data.category=b.category;
   await api("/api/budgets","POST",{...data,month:state.month});return {message:"Budget saved."};
 });
 if(b)$("#category").disabled=true;
}
function editGoal(g){
 const fields=field("Goal name","name",textInput("name",g?.name,"e.g. Emergency fund"))+
 '<div class="form-row">'+field("Target (₹)","target",numberInput("target",g?g.target/100:""))+field("Amount saved (₹)","saved",numberInput("saved",g?g.saved/100:0,"0"))+'</div>'+
 field("Deadline (optional)","deadline",dateInput("deadline",g?.deadline||"",false));
 showEditor(g?"Update savings goal":"Add savings goal","Track your target and current savings.",fields,async data=>{
  await api("/api/goals"+(g?"/"+g.id:""),g?"PUT":"POST",data);return {message:g?"Goal updated.":"Goal added."};
 });
}
function confirmDelete(text,action){
 $("#confirm-text").textContent=text;confirmAction=action;$("#confirm-delete").disabled=false;$("#confirm-dialog").showModal();
}
$("#confirm-delete").addEventListener("click",async()=>{
 if(!confirmAction)return;$("#confirm-delete").disabled=true;
 try{await confirmAction();$("#confirm-dialog").close();await refresh();notify("Record deleted.");}
 catch(e){$("#confirm-dialog").close();notify(e.message,true);}
 finally{$("#confirm-delete").disabled=false;}
});
$("#cancel-delete").onclick=()=>$("#confirm-dialog").close();
$("#editor-form").addEventListener("submit",async e=>{
 e.preventDefault();if(!submitEditor)return;let data=Object.fromEntries(new FormData(e.target));
 $("#save-dialog").disabled=true;$("#form-error").hidden=true;
 try{let result=await submitEditor(data);$("#editor").close();
  if(result.month&&result.month!==state.month)await switchMonth(result.month);else await refresh();
  notify(result.message);
 }catch(err){$("#form-error").textContent=err.message;$("#form-error").hidden=false;}
 finally{$("#save-dialog").disabled=false;}
});
$("#close-dialog").onclick=$("#cancel-dialog").onclick=()=>$("#editor").close();
$("#add-transaction").onclick=()=>editTransaction();
$("#month").addEventListener("change",e=>switchMonth(e.target.value));
$("#load-demo").onclick=async()=>{
 $("#load-demo").disabled=true;
 try{await api("/api/demo","POST");notify("Fictional demo data added.");await switchMonth(currentMonth);}
 catch(e){notify(e.message,true);}
 finally{$("#load-demo").disabled=false;}
};
document.addEventListener("click",e=>{
 const view=e.target.closest("[data-view]");if(view){navigate(view.dataset.view);return;}
 const b=e.target.closest("[data-action]");if(!b)return;
 const action=b.dataset.action, id=Number(b.dataset.id), category=b.dataset.category;
 if(action==="retry"){refresh();return;}if(!state.data)return;
 const rule=state.data.recurring.find(x=>x.id===id);
 const t=state.data.transactions.find(x=>x.id===id),g=state.data.goals.find(x=>x.id===id),budget=state.data.budgets.find(x=>x.category===category);
 if(action==="edit-tx"&&t)editTransaction(t);
 if(action==="delete-tx"&&t)confirmDelete('Delete "'+t.title+'"? This cannot be undone.',()=>api("/api/transactions/"+id,"DELETE"));
 if(action==="new-budget")editBudget();
 if(action==="edit-budget"&&budget)editBudget(budget);
 if(action==="delete-budget"&&budget)confirmDelete('Remove the '+category+' budget limit? Transactions are unchanged.',()=>api("/api/budgets?month="+encodeURIComponent(state.month)+"&category="+encodeURIComponent(category),"DELETE"));
 if(action==="new-goal")editGoal();
 if(action==="new-recurring")editRecurring();
 if(action==="edit-recurring"&&rule)editRecurring(rule);
 if(action==="delete-recurring"&&rule)confirmDelete('Delete the schedule "'+rule.title+'"? Existing posted transactions remain.',()=>api("/api/recurring/"+id,"DELETE"));
 if(action==="post-recurring")postDue();
 if(action==="preview-import")previewImport();
 if(action==="commit-import")commitImport();

 if(action==="edit-goal"&&g)editGoal(g);
 if(action==="delete-goal"&&g)confirmDelete('Delete "'+g.name+'"? This cannot be undone.',()=>api("/api/goals/"+id,"DELETE"));
});
function updateFilter(e){
 const el=e.target;
 if(state.view!=="transactions")return;
 if(el.id==="search")state.query=el.value;
 else if(el.id==="filter-kind")state.kind=el.value;
 else if(el.id==="filter-category")state.category=el.value;
 else if(el.id==="period"){state.period=el.value;render();return;}
 else if(el.id==="filter-day"){if(el.value)state.selectedDay=el.value;}
 else return;
 $("#filtered-results").innerHTML=filteredSummary(getFiltered());
}
document.addEventListener("input",e=>{if(e.target.id==="search")updateFilter(e);});
document.addEventListener("change",e=>{if(e.target.id!=="search")updateFilter(e);});
window.addEventListener("hashchange",()=>{const v=location.hash.slice(1);if(views[v]&&v!==state.view){state.view=v;render();}});
function insightStrip(d){
 const due=d.recurring.filter(r=>r.active&&r.next_day<=today).length;
 const alerts=d.budgets.filter(b=>b.spent>=b.limit*.8).length;
 const top=Object.entries(d.categories).sort((a,b)=>b[1]-a[1])[0];
 const topLabel=top&&top[1]>0?top[0]:"No expenses recorded";
 const topAmount=top&&top[1]>0?money(top[1]):"—";
 return '<div class="insight-strip"><button class="insight-tile" data-view="recurring"><span class="insight-icon">⟳</span><div><strong>'+due+' scheduled '+(due===1?"rule":"rules")+' due</strong><span>Review recurring transactions</span></div><b>›</b></button><button class="insight-tile" data-view="budgets"><span class="insight-icon amber">!</span><div><strong>'+alerts+' budget '+(alerts===1?"alert":"alerts")+'</strong><span>Categories at 80% or more</span></div><b>›</b></button><button class="insight-tile" data-view="reports"><span class="insight-icon">↗</span><div><strong>'+esc(topLabel)+'</strong><span>Largest expense · '+esc(topAmount)+'</span></div><b>›</b></button></div>';
}
function signed(n){return (n>0?"+":n<0?"−":"")+money(Math.abs(n));}
function forecastPanel(f){
 if(f.estimate===null)return empty("More consecutive history needed","Record transactions in at least two consecutive completed months immediately before the forecast.");
 const rows=f.evaluation.length?'<div class="table-wrap"><table class="table"><thead><tr><th>Method</th><th class="right">Mean absolute error</th></tr></thead><tbody>'+f.evaluation.map(e=>'<tr><td>'+esc(e.model)+(f.method===e.model?' <span class="status">Used</span>':'')+'</td><td class="right">'+esc(money(e.mae))+'</td></tr>').join("")+'</tbody></table></div>':empty("Not enough evaluation months","At least four consecutive months are needed to produce one holdout error.");
 return '<div class="muted">Estimated expenses · '+esc(prettyMonth(f.target))+'</div><div class="forecast-number">'+esc(money(f.estimate))+'</div><div class="forecast-method"><span class="status">'+esc(f.method)+'</span><span class="muted">'+f.history.length+' prior months · '+f.horizon+' month horizon</span></div>'+
 '<p class="footnote">'+(f.model_selected?"Method selected using lowest one-step rolling backtest MAE.":"Using the 3-month-average baseline until six months of history allow at least three holdouts.")+'</p>'+rows+'<p class="footnote">Errors are based on '+f.holdouts+' one-month-ahead checks, not an independent test or future accuracy guarantee. Missing months stop the history; partial records may distort estimates. Multi-month forecasts are extrapolations.</p>';
}
function comparisonPanel(d){
 const c=d.comparison;
 if(!c.count)return panel("Month-over-month comparison","Previous recorded month",empty("No previous-month records","Add earlier transactions to compare category totals."));
 if(!d.transactions.length)return panel("Month-over-month comparison","Previous recorded month",empty("No selected-month records","Add transactions for the selected period before comparing."));
 const top=c.category_changes.filter(x=>x.current||x.previous).sort((a,b)=>Math.abs(b.change)-Math.abs(a.change));
 const max=Math.max(...top.flatMap(x=>[x.current,x.previous]),1);
 const chart=top.length?'<div class="comparison-legend"><span><i class="dot"></i>'+esc(prettyMonth(d.month))+'</span><span><i class="dot prior"></i>'+esc(prettyMonth(c.month))+'</span></div>'+top.map(x=>'<div class="compare-row"><div class="between"><strong>'+esc(x.category)+'</strong><span class="'+(x.change>0?"negative":x.change<0?"positive":"muted")+'">'+esc(signed(x.change))+'</span></div><div class="compare-line"><div class="compare-track"><i style="width:'+x.current/max*100+'%"></i></div><span>'+esc(money(x.current))+'</span></div><div class="compare-line"><div class="compare-track previous"><i style="width:'+x.previous/max*100+'%"></i></div><span>'+esc(money(x.previous))+'</span></div></div>').join(""):empty("No expenses in these months","Income-only records have no expense categories to compare.");
 const intro='<div class="comparison-callout"><div><span>Recorded expense change</span><strong>'+esc(signed(d.summary.expenses-c.summary.expenses))+'</strong></div><div><span>Recorded income change</span><strong>'+esc(signed(d.summary.income-c.summary.income))+'</strong></div></div><p class="footnote">Compares recorded totals, not identical elapsed days. The selected month may be incomplete.</p>';
 return panel("Month-over-month comparison","Category-level expense changes",intro+chart);
}
function recurring(d){
 const active=d.recurring.filter(r=>r.active), due=active.filter(r=>r.next_day<=today);
 const future=active.filter(r=>r.next_day>today).sort((a,b)=>a.next_day.localeCompare(b.next_day))[0];
 const monthly=active.filter(r=>r.kind==="expense"&&r.frequency==="monthly").reduce((n,r)=>n+r.amount,0);
 const weekly=active.filter(r=>r.kind==="expense"&&r.frequency==="weekly").reduce((n,r)=>n+r.amount,0);
 const rows=d.recurring.map(r=>'<tr><td class="tx-title">'+esc(r.title)+'</td><td><span class="pill">'+esc(r.category)+'</span></td><td>'+esc(r.frequency==="weekly"?"Weekly":"Monthly")+'</td><td>'+esc(prettyDate(r.next_day))+'</td><td><span class="status '+(r.active&&r.next_day<=today?"warn":"")+'">'+(r.active?(r.next_day<=today?"Due":"Scheduled"):"Paused")+'</span></td><td class="right '+(r.kind==="income"?"positive":"negative")+'">'+esc((r.kind==="income"?"+":"−")+money(r.amount))+'</td><td><div class="actions"><button class="icon-btn" data-action="edit-recurring" data-id="'+r.id+'" aria-label="Edit '+esc(r.title)+'">Edit</button><button class="icon-btn delete" data-action="delete-recurring" data-id="'+r.id+'" aria-label="Delete '+esc(r.title)+'">Delete</button></div></td></tr>').join("");
 const body=rows?'<div class="table-wrap"><table class="table"><thead><tr><th>Description</th><th>Category</th><th>Frequency</th><th>Next due</th><th>Status</th><th class="right">Amount</th><th>Actions</th></tr></thead><tbody>'+rows+'</tbody></table></div>':empty("No recurring transactions","Create a recurring rent, salary or subscription schedule.");
 return '<div class="stat-grid">'+statistic("Active schedules",String(active.length),"Weekly or monthly","⟳")+statistic("Due schedules",String(due.length),"Through today","!","expense")+statistic("Monthly fixed expenses",money(monthly),"Excludes weekly expenses","◫","balance")+statistic("Weekly fixed expenses",money(weekly),future?"Next: "+prettyDate(future.next_day):"No upcoming schedule","↗")+'</div><div class="panel-head"><div><h2>Schedules</h2><p class="subtle">Posting generates local transaction records. It never makes a payment.</p></div><div class="actions"><button class="button secondary" data-action="post-recurring" '+(!due.length?"disabled":"")+'>Post due entries</button><button class="button primary" data-action="new-recurring">＋ New schedule</button></div></div>'+panel("Recurring records","Paused entries are skipped; each rule/date is posted only once.",body);
}
function editRecurring(r){
 const kind=r?.kind||"expense";
 const fields=field("Description","title",textInput("title",r?.title,"e.g. Internet bill"))+
 '<div class="form-row">'+field("Type","kind",'<select id="kind" name="kind"><option value="expense" '+(kind==="expense"?"selected":"")+'>Expense</option><option value="income" '+(kind==="income"?"selected":"")+'>Income</option></select>')+
 field("Amount (₹)","amount",numberInput("amount",r?r.amount/100:""))+'</div>'+
 field("Category","category",'<select id="category" name="category"><option value="Auto">Auto</option>'+options(categories[kind],r?.category)+'</select>')+
 '<div class="form-row">'+field("Frequency","frequency",'<select name="frequency" id="frequency"><option value="monthly" '+(r?.frequency==="monthly"?"selected":"")+'>Monthly</option><option value="weekly" '+(r?.frequency==="weekly"?"selected":"")+'>Weekly</option></select>')+
 field("Next due date","next_day",dateInput("next_day",r?.next_day||today))+'</div>'+
 field("Status","active",'<select id="active" name="active"><option value="true" '+(r?.active===0?"":"selected")+'>Active</option><option value="false" '+(r?.active===0?"selected":"")+'>Paused</option></select>');
 showEditor(r?"Edit schedule":"New recurring schedule","Monthly dates use the same day of the month, clipped to the last day when necessary.",fields,async data=>{
  data.active=data.active==="true";await api("/api/recurring"+(r?"/"+r.id:""),r?"PUT":"POST",data);return {message:"Recurring schedule saved."};
 });
 $("#kind").addEventListener("change",e=>{$("#category").innerHTML='<option value="Auto">Auto</option>'+options(categories[e.target.value]);});
}
async function postDue(){
 const b=$('[data-action="post-recurring"]');if(!b||b.disabled)return;
 b.disabled=true;
 try{const result=await api("/api/recurring/post","POST",{});await refresh();notify(result.posted+" due entries posted. "+result.skipped+" previously posted occurrences skipped.");}
 catch(e){notify(e.message,true);}
 finally{if(b.isConnected)b.disabled=false;}
}
let importContent=null;
function dataTools(d){
 importContent=null;
 return '<div class="dashboard-grid"><section class="panel"><div class="panel-head"><div><h2>Import transactions</h2><p class="subtle">Preview and validate a CSV before committing any records.</p></div><a href="/api/import/template" class="button secondary small">↓ Template</a></div><div class="file-drop"><label for="csv-file">Choose a CSV file (up to 1 MB)</label><input type="file" id="csv-file" accept=".csv,text/csv"><p>Use the exported transaction format or sample template. Amounts are positive INR values; type determines income or expense.</p><button class="button primary" data-action="preview-import">Preview import</button></div><div id="import-result"></div></section>'+
 '<section class="panel"><div class="panel-head"><div><h2>Database backup</h2><p class="subtle">Download a consistent snapshot of all saved data.</p></div></div><p class="footnote">Includes transactions, budgets, goals, schedules and category memory. '+(isPublicDemo?'Contains fictional demo data only.':'The database is private: store your backups securely.')+'</p><a class="button primary" href="/api/backup">↓ Download SQLite backup</a><h3 class="data-subhead">Restore instructions</h3><p class="footnote">'+(isPublicDemo?'To start over here, use Reset demo. A downloaded database can be restored only in the local desktop version.':'Stop Budgetly, back up your existing instance/budget.db, then replace it with a downloaded Budgetly backup renamed budget.db. Restart the app.')+'</p></section></div>'+
 panel("Adaptive category memory","Manual category choices are remembered for matching descriptions.",'<div class="forecast-number">'+d.learned_categories+'</div><p class="footnote">Saved description/type rules. Matching is case-insensitive and normalizes spaces. When no learned rule matches, Budgetly uses keyword rules. You can override a category on any transaction.</p>');
}
async function previewImport(){
 const file=$("#csv-file")?.files[0], result=$("#import-result");
 if(!file){notify("Choose a CSV file first.",true);return;}
 if(file.size>1024*1024){notify("CSV files must be 1 MB or smaller.",true);return;}
 const button=$('[data-action="preview-import"]');button.disabled=true;importContent=null;
 result.innerHTML='<p class="muted">Validating file…</p>';
 try{
  const content=await file.text(), p=await api("/api/import/preview","POST",{csv:content});
  if(state.view!=="data"||!result.isConnected)return;
  importContent=content;
  result.innerHTML='<div class="summary-inline"><span>Valid <strong>'+p.valid+'</strong></span><span>Duplicates <strong>'+p.duplicates+'</strong></span><span>Errors <strong>'+p.error_count+'</strong></span></div>'+
  (p.errors.length?'<div class="form-error">'+p.errors.map(e=>'Row '+e.row+': '+esc(e.error)).join("<br>")+'</div>':transactionTable(p.sample.map((t,i)=>({...t,id:i})),false))+
  '<p class="footnote">Exact matches across description, type, category, amount and date are skipped to prevent duplicate imports, including repeated rows in the same file.</p><button class="button primary" data-action="commit-import" '+(p.error_count||!p.valid?"disabled":"")+'>Import '+p.valid+' records</button>';
 }catch(e){result.innerHTML='<p class="form-error">'+esc(e.message)+'</p>';}
 finally{if(button.isConnected)button.disabled=false;}
}
async function commitImport(){
 if(!importContent)return;
 const b=$('[data-action="commit-import"]');b.disabled=true;
 try{const p=await api("/api/import","POST",{csv:importContent});await refresh();notify(p.imported+" rows imported; "+p.duplicates+" exact duplicates skipped.");}
 catch(e){notify(e.message,true);if(b.isConnected)b.disabled=false;}
}
document.addEventListener("change",e=>{if(e.target.id==="csv-file"){importContent=null;$("#import-result").innerHTML="";}});
if(isPublicDemo){
  let resetting=false;
  const reset=async()=>{
    if(resetting||!window.confirm("Clear all transactions, budgets, savings goals and recurring schedules in this demo? This cannot be undone."))return;
    resetting=true;
    const buttons=[$("#reset-public-demo"),$("#reset-public-demo-main"),$("#add-transaction")];
    const labels=buttons.slice(0,2).map(b=>b.textContent);
    buttons.forEach(b=>b.disabled=true);
    buttons.slice(0,2).forEach(b=>b.textContent="Resetting…");
    ++requestId;
    try{
      await demoRequest("/api/reset-demo","POST");
      state.data=null;state.query="";state.kind="all";state.category="all";state.period="month";
      state.month=currentMonth;state.selectedDay=today;$("#month").value=state.month;
      navigate("overview");
      await refresh();
      if(state.data)notify("Demo cleared. Add your first transaction or load fictional sample data.");
    }catch(error){notify(error.message,true);}
    finally{
      resetting=false;
      buttons.slice(0,2).forEach((b,i)=>b.textContent=labels[i]);
      buttons.forEach(b=>b.disabled=false);
    }
  };
  $("#reset-public-demo").addEventListener("click",reset);
  $("#reset-public-demo-main").addEventListener("click",reset);
  document.addEventListener("click",async e=>{
    const link=e.target.closest("a[href]");
    if(!link)return;
    const url=new URL(link.href,location.href);
    if(url.origin!==location.origin||!["/api/export","/api/backup","/api/import/template"].includes(url.pathname))return;
    e.preventDefault();
    try{
      const data=await demoRequest(url.pathname+url.search);
      const bytes=Uint8Array.from(atob(data.download),c=>c.charCodeAt(0));
      const blob=new Blob([bytes],{type:data.mime});
      const objectURL=URL.createObjectURL(blob), a=document.createElement("a");
      a.href=objectURL;a.download=data.filename;document.body.appendChild(a);a.click();a.remove();
      setTimeout(()=>URL.revokeObjectURL(objectURL),1000);
    }catch(error){notify(error.message,true);}
  });
}
if(views[location.hash.slice(1)])state.view=location.hash.slice(1);
updateChrome();refresh();
