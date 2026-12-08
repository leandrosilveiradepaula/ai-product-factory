import {ConsoleStateSurface} from "./state-surface";

export default function Loading(){return <div role="status" aria-live="polite" aria-atomic="true"><ConsoleStateSurface kind="loading" title="Carregando dados da Factory">Aguarde enquanto o Console confirma o estado mais recente do Control Plane.</ConsoleStateSurface></div>;}
