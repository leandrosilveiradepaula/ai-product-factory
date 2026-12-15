"use client";
import {useEffect} from "react";
import {RouteError} from "./route-error";
export default function ConsoleError({reset}:{error:Error & {digest?:string};reset:()=>void}){useEffect(()=>{console.error("console_route_render_failed");},[]);return <div role="alert" aria-live="assertive" aria-atomic="true"><RouteError title="Esta tela está indisponível" reset={reset}/><button type="button" className="visuallyHiddenStatus" onClick={reset}>Tentar novamente</button></div>;}
