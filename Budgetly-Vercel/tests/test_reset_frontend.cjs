// Exercises the actual app.js reset handler against a locally running Flask demo.
// This is a DOM-stub integration test, not a full real-browser test.
const vm=require("node:vm"), fs=require("node:fs"), assert=require("node:assert/strict");
const path=require("node:path");
const base=process.env.BUDGETLY_TEST_URL||"http://127.0.0.1:5074";
const store=new Map(), nodes=new Map();
let confirmation=true;
function node(id){
 if(!nodes.has(id))nodes.set(id,{textContent:id==="#category-data"?JSON.stringify({expense:[],income:[]}):"Reset demo",value:"",hidden:false,disabled:false,innerHTML:"",dataset:{},handlers:{},classList:{toggle(){}},addEventListener(type,fn){this.handlers[type]=fn},setAttribute(){},removeAttribute(){}});
 return nodes.get(id);
}
function context(){
 const c=vm.createContext({document:{querySelector:node,querySelectorAll:()=>[],body:{dataset:{publicDemo:"true"}},addEventListener(){}},window:{confirm:()=>confirmation,addEventListener(){}},location:{hash:"",href:base,origin:base},sessionStorage:{getItem:k=>store.get(k)||null,setItem:(k,v)=>store.set(k,v)},fetch:(url,opts)=>fetch(base+url,opts),setTimeout:()=>0,clearTimeout(){},console,Intl,URL});
 vm.runInContext(fs.readFileSync(path.join(__dirname,"../public/static/app.js"),"utf8"),c);
 return c;
}
(async()=>{
 let c=context();
 await vm.runInContext("refresh()",c);
 const original=vm.runInContext("state.data.summary.expenses",c);
 assert(original>0);
 await vm.runInContext('api("/api/transactions","POST",{title:"Test new groceries",kind:"expense",amount:100,category:"Auto",day:today})',c);
 await vm.runInContext("refresh()",c);
 assert.equal(vm.runInContext("state.data.summary.expenses",c),original+10000);
 confirmation=false;
 await node("#reset-public-demo-main").handlers.click();
 assert.equal(vm.runInContext("state.data.summary.expenses",c),original+10000);
 confirmation=true;
 await node("#reset-public-demo-main").handlers.click();
 assert.equal(vm.runInContext("state.data.summary.expenses",c),0);
 assert.equal(vm.runInContext("state.data.summary.income",c),0);
 assert(node("#content").innerHTML.includes("₹0.00"));
 assert.equal(node("#demo-banner").hidden,false);
 // Simulate reload using the same tab-scoped sessionStorage.
 c=context();
 await vm.runInContext("refresh()",c);
 assert.equal(vm.runInContext("state.data.summary.income",c),0);
 assert.equal(vm.runInContext("state.data.transactions.length",c),0);
 await vm.runInContext('api("/api/transactions","POST",{title:"New fictional income",kind:"income",amount:5000,category:"Auto",day:today})',c);
 await vm.runInContext("refresh()",c);
 assert.equal(vm.runInContext("state.data.summary.income",c),500000);
 await node("#reset-public-demo").handlers.click();
 assert.equal(vm.runInContext("state.data.summary.income",c),0);
 console.log("PASS: both actual reset handlers, cancel, zero rendering, reload persistence, and new entries.");
})().catch(e=>{console.error(e);process.exitCode=1});
