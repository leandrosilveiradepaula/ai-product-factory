"use client";
import {RouteError} from "./route-error";
export default function ConsoleError({reset}:{error:Error & {digest?:string};reset:()=>void}){return <div role="alert" aria-live="assertive" aria-atomic="true"><RouteError title="Esta tela está indisponível" reset={reset}/></div>;}
