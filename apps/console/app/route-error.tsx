"use client";

import {useEffect} from "react";
import {ConsoleStateSurface} from "./state-surface";

export function RouteError({title,reset}:{title:string;reset:()=>void}){
 useEffect(()=>{console.error("console_route_render_failed");},[]);
 return <ConsoleStateSurface kind="unavailable" title={title} action={<button type="button" className="primary" onClick={reset}>Tentar novamente</button>}>
  Nenhuma ação foi confirmada. Recarregue esta consulta; se o problema continuar, investigue o estado operacional antes de assumir que não há registros.
 </ConsoleStateSurface>;
}
