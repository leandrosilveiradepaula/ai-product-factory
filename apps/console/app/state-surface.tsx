import type {ReactNode} from "react";

export function ConsoleStateSurface({kind,title,children,action}:{kind:"loading"|"unavailable";title:string;children:ReactNode;action?:ReactNode}){
 return <section className={`consoleStateSurface ${kind}`} role={kind==="loading"?"status":"alert"} aria-live={kind==="loading"?"polite":"assertive"} aria-atomic="true">
  <div className="consoleStateMarker" aria-hidden>{kind==="loading"?"…":"!"}</div>
  <div><strong>{title}</strong><p>{children}</p>{action}</div>
 </section>;
}
