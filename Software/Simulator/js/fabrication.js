(function(){
'use strict';
const n=v=>+v.toFixed(5),rect=(w,h)=>[{x:0,y:0},{x:w,y:0},{x:w,y:h},{x:0,y:h}];
function parts(g){
 const bodies=window.MotioGeometry.bodies(g,window.MotioBOM.referencePose(g)),deck=bodies.find(b=>b.id==='BASE');
 const W=g.base.width,H=g.base.height,w=g.box.wall,wallH=-g.box.bottom-g.box.bottomThickness;
 const rib=[{x:0,y:0},{x:W-2*w,y:0},{x:W-2*w,y:30},{x:254,y:30},{x:254,y:36},{x:234,y:36},{x:234,y:30},{x:104,y:30},{x:104,y:36},{x:84,y:36},{x:84,y:30},{x:0,y:30}];
 return [
  {id:'top-plate',bom:'BASE',qty:1,title:'Bovenplaat · MDF 6 mm · één plaat',width:W,height:H,outline:rect(W,H),holes:deck.holes.map(h=>({x:h.x+deck.x,y:h.y+deck.y,r:h.r})),slots:deck.slots.map(s=>({x:s.x+deck.x,y:s.y+deck.y,w:s.w,l:s.l}))},
  {id:'bottom',bom:'BOTTOM',qty:1,title:'Bodem · MDF 6 mm',width:W,height:H,outline:rect(W,H),holes:[]},
  {id:'front-back',bom:'WALL-FB',qty:2,title:'Voor- / achterwand · MDF 6 mm',width:W,height:wallH,outline:rect(W,wallH),holes:[]},
  {id:'side',bom:'WALL-LR',qty:2,title:'Zijwand · MDF 6 mm',width:H-2*w,height:wallH,outline:rect(H-2*w,wallH),holes:[]},
  {id:'rib',bom:'RIB',qty:2,title:'Rib · MDF 6 mm · 30 mm web + 6 mm tanden',width:W-2*w,height:36,outline:rib,holes:[]},
  {id:'platter',bom:'PL',qty:1,title:'Plateau · MDF 6 mm · M3-koppen achteraf verzinken',width:g.paper.radius*2,height:g.paper.radius*2,circle:{x:g.paper.radius,y:g.paper.radius,r:g.paper.radius},holes:[{x:g.paper.radius,y:g.paper.radius,r:2.8},...Array.from({length:4},(_,i)=>({x:g.paper.radius+g.hub.boltRadius*Math.cos(i*Math.PI/2),y:g.paper.radius+g.hub.boltRadius*Math.sin(i*Math.PI/2),r:1.7}))]}
 ];
}
function entities(part){
 const paths=[];
 if(part.outline)paths.push({points:part.outline});
 if(part.circle)paths.push({circle:part.circle});
 for(const h of part.holes||[])paths.push({circle:h});
 for(const s of part.slots||[])paths.push({points:rect(s.w,s.l).map(p=>({x:p.x+s.x-s.w/2,y:p.y+s.y-s.l/2}))});
 return paths;
}
function dxf(part){
 const out=['0','SECTION','2','HEADER','9','$INSUNITS','70','4','0','ENDSEC','0','SECTION','2','ENTITIES'];
 for(const path of entities(part))if(path.circle){const c=path.circle;out.push('0','CIRCLE','8','CUT','10',String(n(c.x)),'20',String(n(-c.y)),'30','0','40',String(n(c.r)));}
 else {out.push('0','LWPOLYLINE','8','CUT','90',String(path.points.length),'70','1');for(const p of path.points)out.push('10',String(n(p.x)),'20',String(n(-p.y)));}
 return [...out,'0','ENDSEC','0','EOF'].join('\r\n');
}
function cuts(part){return entities(part).map(p=>p.circle?'<circle cx="'+n(p.circle.x)+'" cy="'+n(p.circle.y)+'" r="'+n(p.circle.r)+'"/>':'<polygon points="'+p.points.map(v=>n(v.x)+','+n(v.y)).join(' ')+'"/>').join('');}
function svg(part){return '<svg xmlns="http://www.w3.org/2000/svg" width="'+part.width+'mm" height="'+part.height+'mm" viewBox="0 0 '+part.width+' '+part.height+'"><title>'+part.title+'</title><g fill="none" stroke="#000" stroke-width="0.1">'+cuts(part)+'</g></svg>';}
function layout(g){
 const width=1220,height=2440,gap=12,placements=[];let x=gap,y=gap,row=0;
 for(const p of parts(g))for(let i=0;i<p.qty;i++){
  if(x+p.width+gap>width){x=gap;y+=row+gap;row=0;}
  if(y+p.height+gap>height)throw Error('Laserdelen passen niet op de grondplaat');
  placements.push({id:p.id,index:i,x,y,width:p.width,height:p.height,part:p});x+=p.width+gap;row=Math.max(row,p.height);
 }
 return {width,height,usedHeight:y+row+gap,placements};
}
function layoutSVG(g){const l=layout(g);return '<svg xmlns="http://www.w3.org/2000/svg" width="'+l.width+'mm" height="'+l.height+'mm" viewBox="0 0 '+l.width+' '+l.height+'"><title>SIMV7 · alle 6 mm MDF-delen · geen kerfcompensatie</title><g fill="none" stroke="#000" stroke-width="0.1">'+l.placements.map(p=>'<g transform="translate('+p.x+' '+p.y+')">'+cuts(p.part)+'</g>').join('')+'</g></svg>';}
function printParts(g){
 const pose=window.MotioBOM.referencePose(g),bodies=window.MotioGeometry.bodies(g,pose),rows=window.MotioBOM.create(g).filter(r=>r.method==='3D-printen');
 return rows.map(row=>{
  const first=bodies.find(b=>b.bom===row.id),parts=bodies.filter(b=>b.bom===row.id&&b.instance===first.instance),key=row.id.slice(-1);
  let origin={x:first.x,y:first.y},angle=0,rotate=[0,0,0];
  if(row.id.startsWith('K-')){origin=g[key].pivot;angle=-pose.q[key];if(key==='B')rotate=[180,0,0];}
  if(row.id.startsWith('L-')){origin=key==='A'?pose.a:pose.b;angle=-Math.atan2(pose.pen.y-origin.y,pose.pen.x-origin.x);}
  if(row.id==='KNOB')rotate=[0,90,0];
  return {id:row.id,name:row.name,qty:row.qty,filename:'MOTIO-V7-'+row.id+'.stl',origin,angle,rotate,parts};
 });
}
// Separate replacement for the physically loose PEN clamp; keep the V7 originals.
function pen2Part(g){
 const item=structuredClone(printParts(g).find(p=>p.id==='PEN'));
 item.id='PEN2';item.name='PLA-penhouder met nauwere, soepelere asklem';item.filename='MOTIO-V7-PEN2.stl';
 const holder=item.parts.find(p=>p.id==='holder'),bottom=holder.z-holder.h/2;
 const bore=holder.holes.find(h=>!h.axis);bore.r=10;
 // Two axial sections reduce the lower collar wall from 3.9 to 2.5 mm.
 // Rebase every cutter so the M4 chamber and shaft shoulder stay in place.
 const section=(id,z,h,r,inner)=>({...structuredClone(holder),id,z,h,r,inner,
  holes:holder.holes.map(c=>({...c,z:(c.z||0)+holder.z-z})),
  slots:holder.slots.map(c=>({...c,z:bottom+5-z,h:10.02,l:2}))});
 // Stop the relief below the M4 chamber (its lowest point is z=6.6).
 const collar=section('holderCollar',bottom+3.2,6.4,12.5,10);
 const upper=section('holder',bottom+14.2,15.6,holder.r,holder.inner);
 item.parts=item.parts.flatMap(p=>p.id==='holder'?[collar,upper]:[p]);
 // Preserve each ear's wall and captive nut by moving the whole ear outward.
 for(const p of item.parts){
  p.bom='PEN2';p.mount='PEN2';
  if(p.id.startsWith('holderEar'))p.y+=Math.sign(p.y-holder.y)*.5;
 }
 item.revision={replaces:'MOTIO-V7-PEN.stl',shaftDiameter:19.9,boreDiameter:20,
  shaftEngagement:7.5,boreDepth:8.01,slotWidth:2,slotDepth:10.01,
  collarOuterDiameter:25,collarHeight:6.4,collarWall:2.5,
  clampBolt:'M3x20',physicalValidation:false};
 return item;
}
// M3 hardware for PEN3 and KNOB2. Pockets keep the clearance of the existing M3 pocket.
const M3={hole:1.7,nutRadius:3.3,knobPocket:2.6,trapThick:2.8,trapWall:3.8};
// Captive nut trap, corner down: the nut centres itself in the V on the screw axis. Above the
// nut the walls run straight up to trapWall, so at the print pause the nut lies fully below the
// print and the nozzle passes over it; then a 45° roof closes the pocket without support.
// Built from shapes print-parts.py already cuts: hexagon + box + a square on its corner (roof).
function nutTrap(at,axis){
 const half=M3.nutRadius*Math.cos(Math.PI/6),wall=M3.trapWall,thick=M3.trapThick;
 const across=axis.angle?{w:2*half,l:thick}:{w:thick,l:2*half};
 return {holes:[{...axis,...at,r:M3.nutRadius,h:thick,segments:6},
   {...axis,...at,z:at.z+wall,r:half,h:thick,segments:4}],
  slots:[{...at,z:at.z+wall/2,...across,h:wall}]};
}
// PEN3: the pen clamp moves opposite the shaft clamp, so the slot can run the full height.
// Both M3 nuts are captive, inserted during a print pause.
function pen3Part(g){
 const item=pen2Part(g);
 item.id='PEN3';item.name='PLA-penhouder met doorlopende sleuf en ingekapselde M3-moeren';item.filename='MOTIO-V7-PEN3.stl';
 const sections=item.parts.filter(p=>p.id==='holder'||p.id==='holderCollar');
 const bottom=Math.min(...sections.map(p=>p.z-p.h/2)),middle=bottom+11;
 for(const s of sections){
  const z=middle-s.z,bore=s.holes.find(h=>!h.axis),trap=nutTrap({x:-10.7,y:0,z},{axis:'x'});
  // Pad chamber ends at 8.5 mm (was 9.5) to leave 0.8 mm of PLA before the nut.
  s.holes=[bore,{axis:'x',x:-10,y:0,z,r:M3.hole,h:12},{axis:'x',x:-6.5,y:0,z,r:4.4,h:4},...trap.holes];
  s.slots=[{x:12,y:0,z,w:24,l:2,h:24},...trap.slots];
 }
 // Ears grow from 8 to 12 mm high to fit the trap's roof; the bolt stays 4 mm above the bed.
 for(const ear of item.parts.filter(p=>p.id.startsWith('holderEar'))){
  ear.z+=2;ear.h=12;ear.holes=[{...ear.holes[0],z:-2}];
  if(ear.id==='holderEar1'){const trap=nutTrap({x:1.5,y:.65,z:-2},{axis:'x',angle:Math.PI/2});ear.holes.push(...trap.holes);ear.slots=trap.slots;}
 }
 for(const p of item.parts){p.bom='PEN3';p.mount='PEN3';}
 item.revision={replaces:'MOTIO-V7-PEN2.stl',penClamp:'M3, opposite the shaft clamp',slot:'full height',
  captiveNuts:['M3 pen clamp','M3 shaft clamp'],nutOrientation:'corner down',padChamberEnd:8.5,earHeight:12,
  physicalValidation:false};
 return item;
}
function knob2Part(g){
 const item=structuredClone(printParts(g).find(p=>p.id==='KNOB'));
 item.id='KNOB2';item.name='PLA-handknop voor M3-penklemschroef';item.filename='MOTIO-V7-KNOB2.stl';
 const knob=item.parts[0],face=knob.w/2;
 knob.holes=[{axis:'x',x:0,y:0,r:M3.hole,h:10},
  {axis:'x',x:face+.05-M3.knobPocket/2,y:0,r:M3.nutRadius,h:M3.knobPocket,segments:6}];
 knob.bom='KNOB2';knob.mount='KNOB2';
 item.revision={replaces:'MOTIO-V7-KNOB.stl',screw:'M3',physicalValidation:false};
 return item;
}
window.MotioFabrication={parts,entities,svg,dxf,layout,layoutSVG,printParts,pen2Part,pen3Part,knob2Part};
})();
