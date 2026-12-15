"use client";
import {RouteError} from "../route-error";
export default function Error({reset}:{error:Error & {digest?:string};reset:()=>void}){return <RouteError title="A central de execução está indisponível" reset={reset}/>;}
