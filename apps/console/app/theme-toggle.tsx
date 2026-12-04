"use client";
import {useEffect,useState} from "react";
type Theme="dark"|"light";
const storageKey="factory-console-theme-v1";
export function ThemeToggle(){
 const [theme,setTheme]=useState<Theme>("dark");
 useEffect(()=>{const saved=window.localStorage.getItem(storageKey);if(saved==="light"||saved==="dark"){setTheme(saved);document.documentElement.dataset.theme=saved;}},[]);
 const toggle=()=>setTheme(current=>{const next=current==="dark"?"light":"dark";document.documentElement.dataset.theme=next;window.localStorage.setItem(storageKey,next);return next;});
 return <button type="button" className="themeToggle" onClick={toggle} aria-label={theme==="dark"?"Ativar tema claro":"Ativar tema escuro"}>{theme==="dark"?"Tema claro":"Tema escuro"}</button>;
}
