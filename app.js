const $=id=>document.getElementById(id);
let oil=[], fuels={};
const fuelNames={premium:"Gasolina Premium",regular:"Gasolina Regular",diesel:"Gasoil Óptimo",diesel_regular:"Gasoil Regular"};
const money=(v,n=2)=>Number(v).toLocaleString("en-US",{minimumFractionDigits:n,maximumFractionDigits:n});
async function load(){
 try{
  const [o,f]=await Promise.all([fetch("./data/oil.json").then(r=>{if(!r.ok)throw Error("oil");return r.json()}),fetch("./data/fuel.json").then(r=>{if(!r.ok)throw Error("fuel");return r.json()})]);
  oil=o.observations||[];fuels=f.fuels||{};
  $("updated").textContent="Updated "+(f.updated_at||o.updated_at||"");
  render();
 }catch(e){$("updated").textContent="Unable to load current data";$("chart").textContent="Data files could not be loaded."}
}
function render(){
 const key=$("fuelType").value, fs=fuels[key]||[], latestF=fs[fs.length-1], latestO=oil[oil.length-1];
 $("fuelName").textContent=fuelNames[key];
 $("fuel").textContent=latestF?"RD$ "+money(latestF.price):"—";
 $("fueldate").textContent=latestF?"Effective "+latestF.date:"No MICM records loaded";
 $("oil").textContent=latestO?"$"+money(latestO.price):"—";
 $("oildate").textContent=latestO?latestO.date:"No WTI observations";
 const dates=Array.from(new Set(oil.map(x=>x.date).concat(fs.map(x=>x.date)))).sort();
 const lastFuelFor=day=>fs.filter(x=>x.date<=day).slice(-1)[0];
 $("rows").innerHTML=dates.slice(-16).reverse().map(day=>{
  const o=oil.find(x=>x.date===day),f=lastFuelFor(day);
  return "<tr><td>"+day+"</td><td>"+(f?"RD$ "+money(f.price):"—")+"</td><td>"+(o?"$"+money(o.price):"—")+"</td></tr>";
 }).join("")||'<tr><td colspan="3">No observations available.</td></tr>';
 draw(dates,fs);
}
function draw(dates,fs){
 const points=[];
 let last=null;
 for(const day of dates){const f=fs.find(x=>x.date===day);if(f)last=f;if(last)points.push({date:day,fuel:last.price})}
 const oilPoints=dates.map(day=>oil.find(x=>x.date===day)).filter(Boolean);
 if(!points.length&&!oilPoints.length){$("chart").textContent="No observations available yet.";return}
 const W=900,H=270,p=42;
 function line(data,key,color){
  if(data.length<1)return "";
  const vals=data.map(x=>x[key]),min=Math.min(...vals),max=Math.max(...vals);
  const pts=data.map((x,i)=>[p+i*(W-2*p)/Math.max(1,data.length-1),H-p-(x[key]-min)/(max-min||1)*(H-2*p)]);
  return '<polyline fill="none" stroke="'+color+'" stroke-width="3" stroke-linejoin="round" stroke-linecap="round" points="'+pts.map(x=>x.join(",")).join(" ")+'"/>';
 }
 $("chart").innerHTML='<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="Historical fuel and WTI prices"><g stroke="#344651"><path d="M'+p+' '+p+'H'+(W-p)+'M'+p+' '+(H/2)+'H'+(W-p)+'M'+p+' '+(H-p)+'H'+(W-p)+'"/></g>'+line(points,"fuel","#54d6bd")+line(oilPoints,"price","#ffbd69")+'<text x="'+p+'" y="'+(H-10)+'" fill="#9eafb9" font-size="11">'+dates[0]+'</text><text x="'+(W-p)+'" y="'+(H-10)+'" fill="#9eafb9" text-anchor="end" font-size="11">'+dates[dates.length-1]+'</text></svg>';
}
$("fuelType").addEventListener("change",render);
load();
