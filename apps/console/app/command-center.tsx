"use client";

import Link from "next/link";
import {useEffect,useState} from "react";

const destinations=[
 {href:"/projects",label:"Abrir portfólio",detail:"Produtos e próximo passo"},
 {href:"/queue",label:"Ver execução",detail:"Fila, trabalho e bloqueios"},
 {href:"/gates",label:"Revisar decisões",detail:"Gates humanos pendentes"},
 {href:"/projects/new",label:"Novo produto",detail:"Registrar uma solicitação"},
];

export function CommandCenter(){
 const [open,setOpen]=useState(false);
 useEffect(()=>{
  const onKey=(event:KeyboardEvent)=>{if((event.metaKey||event.ctrlKey)&&event.key.toLowerCase()==="k"){event.preventDefault();setOpen(value=>!value);} if(event.key==="Escape")setOpen(false);};
  window.addEventListener("keydown",onKey);return()=>window.removeEventListener("keydown",onKey);
 },[]);
 return <><button type="button" className="commandCenterTrigger" onClick={()=>setOpen(true)} aria-haspopup="dialog"><span>Ir para…</span><kbd>Ctrl K</kbd></button>
 {open?<div className="commandCenterBackdrop" role="presentation" onMouseDown={()=>setOpen(false)}><section className="commandCenter" role="dialog" aria-modal="true" aria-label="Central de comando" onMouseDown={event=>event.stopPropagation()}>
  <div><span className="eyebrow">Central de comando</span><h2>Ações e áreas da Factory</h2><p>Atalhos de navegação; nenhum comando operacional é executado aqui.</p></div>
  <div className="commandCenterList">{destinations.map(item=><Link key={item.href} href={item.href} onClick={()=>setOpen(false)}><span><strong>{item.label}</strong><small>{item.detail}</small></span><span aria-hidden="true">→</span></Link>)}</div>
  <button type="button" className="secondary" onClick={()=>setOpen(false)}>Fechar</button>
 </section></div>:null}</>;
}
