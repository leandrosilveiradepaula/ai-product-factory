export const CONSOLE_AREAS=[
 {id:"overview",label:"Visão geral",href:"/",description:"Portfólio, atenção humana e próximos passos comprovados."},
 {id:"products",label:"Produtos",href:"/projects",description:"Workspace, requisitos, entregas e histórico por produto."},
 {id:"execution",label:"Execução",href:"/queue",description:"Fila, trabalho observado, recuperação e causas."},
 {id:"decisions",label:"Decisões",href:"/gates",description:"Gates humanos e ações externas que realmente precisam de você."},
 {id:"administration",label:"Administração",href:"/configuration",description:"Políticas, integrações, auditoria, custos e operadores."},
] as const;

export type PortfolioSignalInput={
 key:string;
 stage:string;
 active:boolean;
 updatedAt:string;
 repository:string|null;
 preview:{provider:string|null;mode:string|null;required:boolean|null;evidenceSource:string|null;evidenceCommit:string|null}|null;
};

export type PortfolioSignal={
 lastActivity:string;
 nextAction:string;
 preview:string;
};

function persistedTimestamp(value:string){
 const timestamp=Date.parse(value);
 return Number.isFinite(timestamp)?new Date(timestamp).toLocaleString("pt-BR"):null;
}

// Portfolio copy is intentionally derived only from persisted fields. It never
// turns a lifecycle stage, a provider response, or a timestamp into readiness.
export function portfolioSignal(project:PortfolioSignalInput):PortfolioSignal{
 const updatedAt=persistedTimestamp(project.updatedAt);
 const lastActivity=updatedAt?`Registro atualizado em ${updatedAt}`:"Última atividade indisponível";
 const nextAction=!project.active
  ?"Controle do projeto não está ativo; abrir o workspace para verificar a ação autorizada."
  :project.stage==="human_gate"||project.stage==="release"
   ?"Verificar decisões humanas pendentes antes de qualquer liberação."
   :project.stage==="operations"
    ?"Revisar a avaliação global; operação registrada não comprova prontidão do produto."
    :"Abrir o workspace para verificar o trabalho, as evidências e o próximo passo registrado.";
 const preview=project.preview?.evidenceSource&&project.preview.evidenceCommit
  ?`Evidência de Preview: ${project.preview.evidenceSource} · ${project.preview.evidenceCommit.slice(0,12)}`
  :project.preview?.required===false
   ?"Preview não aplicável por política registrada."
   :"Nenhum Preview verificado foi comprovado neste inventário.";
 return {lastActivity,nextAction,preview};
}
