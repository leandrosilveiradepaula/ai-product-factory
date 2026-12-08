"""User-first Console information architecture: mobile, gating and honesty contracts."""
from pathlib import Path
import re
import unittest

ROOT=Path(__file__).resolve().parents[1]
APP=ROOT/"apps/console/app"
NAV=(APP/"nav.tsx").read_text(encoding="utf-8")
SHELL=(APP/"shell.tsx").read_text(encoding="utf-8")
HOME=(APP/"page.tsx").read_text(encoding="utf-8")
PROJECTS=(APP/"projects/page.tsx").read_text(encoding="utf-8")
PROJECT=(APP/"projects/[key]/page.tsx").read_text(encoding="utf-8")
WORKSPACE_NAV=(APP/"projects/[key]/workspace-navigation.tsx").read_text(encoding="utf-8")
CSS=(APP/"globals.css").read_text(encoding="utf-8")
STATE_SURFACE=(APP/"state-surface.tsx").read_text(encoding="utf-8")
INVENTORY=(ROOT/"apps/console/lib/operational-health-inventory.ts").read_text(encoding="utf-8")
CONTROL_PLANE=(ROOT/"apps/console/lib/control-plane.ts").read_text(encoding="utf-8")
BROWSER=(ROOT/"scripts/capture_authenticated_console.mjs").read_text(encoding="utf-8")
COMMAND_CENTER=(APP/"command-center.tsx").read_text(encoding="utf-8")
INTAKE=(APP/"projects/new/intake-form.tsx").read_text(encoding="utf-8")
NEW_PROJECT=(APP/"projects/new/page.tsx").read_text(encoding="utf-8")
REVIEW=(APP/"projects/new/review/page.tsx").read_text(encoding="utf-8")


class ConsoleInformationArchitectureTests(unittest.TestCase):
    def test_five_primary_product_areas_and_advanced_routes_are_preserved(self):
        block=NAV.split("const primaryItems=[",1)[1].split("];",1)[0]
        self.assertEqual(re.findall(r'href:"([^"]+)"',block),["/","/projects","/queue","/gates","/configuration"])
        advanced=NAV.split("const advancedGroups=[",1)[1].split("];",1)[0]
        for route in ("/runs","/agents","/orchestration","/evals",
                      "/deployments","/usage","/audit","/admin/operators"):
            with self.subTest(route=route):
                self.assertIn('href:"'+route+'"',advanced)
        self.assertIn("<details key={pathname} className=\"navAdvanced\" open={advancedActive}>",NAV)
        self.assertIn('className="navAdvancedToggle"',NAV)
        self.assertIn('aria-current={isActive?"page":undefined}',NAV)
        self.assertIn('href==="/gates"&&count!==null&&count!==undefined&&count>0',NAV)

    def test_shell_keeps_decisions_visible_but_removes_global_duplicate_ctas(self):
        self.assertNotIn('className="topbarWork"',SHELL)
        self.assertNotIn('className="mobileNewProject"',SHELL)
        self.assertEqual(SHELL.count('<ConsoleNav attentionCount={attention?.pendingHumanGateCount??null} onNavigate={rememberNavigation}/>'),2)
        self.assertIn("pendingIntegrationActionCount",SHELL)
        self.assertIn("configuração de integração",SHELL)
        self.assertIn('onNavigate?.(href)',NAV)
        self.assertIn('className="mobileNav" key={pathname}',SHELL)
        self.assertIn('<nav className="mobileQuickNav" aria-label="Navegação rápida">',SHELL)
        for route in ('href="/"','href="/projects"','href="/gates"'):
            self.assertIn(route,SHELL)
        self.assertIn('attentionUnavailable',SHELL)
        self.assertIn('className="projectHumanAttention"',SHELL)
        self.assertIn('context.advanced?<details className="technicalRouteHelp"',SHELL)
        self.assertNotIn('className={context.advanced?"screenGuide advanced":"screenGuide"}',SHELL)

    def test_home_shows_real_projects_and_actionable_approvals_first(self):
        self.assertIn('getHumanGates(30,true)',HOME)
        self.assertIn('g.status==="pending"&&g.actionable',HOME)
        self.assertIn('trackedProjects.map',HOME)
        self.assertIn('getPortfolioOverview()',HOME)
        self.assertIn('portfolio.trackedPendingTasks',HOME)
        self.assertIn('portfolio.historicalFailureRecords',HOME)
        self.assertIn('portfolioProjectControlLabel(p)',HOME)
        self.assertNotIn('Falhas / fila de erro',HOME)
        self.assertNotIn('attentionCard danger',HOME)
        self.assertIn('{requiresDecision?<section className="homeFocus warning"',HOME)
        self.assertIn('aria-labelledby="home-decisions-heading"',HOME)
        self.assertNotIn('Onde começar',HOME)
        self.assertNotIn('Escolha um produto para acompanhar',HOME)
        self.assertNotIn('overviewAction',HOME)
        self.assertEqual(HOME.count('href="/projects/new"'),1)
        self.assertLess(HOME.index('className="homeFocus warning"'),HOME.index('className="section homeProjects"'))
        self.assertIn('className="homeProjectGrid"',HOME)
        self.assertIn('className="homeSummary"',HOME)
        self.assertIn('className="homeQuietStatus"',HOME)
        self.assertIn('className="technicalDetails homeTechnicalDetails"',HOME)
        self.assertIn('className="overviewActivityDetails"',HOME)
        self.assertIn('humanizeStatus(p.stage)',HOME)
        self.assertNotIn('label="orquestrador online"',HOME)
        self.assertNotIn('getHumanGates(8)',HOME)
        self.assertNotIn('\\${recentRuns.length}',HOME)

    def test_overview_portfolio_uses_persisted_preview_evidence_without_inference(self):
        for required in ('repository:string|null', 'preview:{provider:string|null',
                         'function previewObservation', 'evidenceCommit:evidence?optionalText(evidence.commit_sha):null',
                         'repository:optionalText(row.repository),preview:previewObservation(row.manifest)'):
            with self.subTest(required=required):
                self.assertIn(required,INVENTORY)
        self.assertIn('select:"id,project_key,name,repository,lifecycle_stage,is_active,updated_at,manifest,created_at"',CONTROL_PLANE)
        self.assertIn('const signal=portfolioSignal({key:p.key,stage:p.stage,active:p.active,updatedAt:p.updatedAt,repository:p.repository,preview:p.preview});',HOME)
        self.assertIn('className="homeProductFacts"',HOME)
        self.assertIn('Nenhum Preview verificado foi comprovado neste inventário.',(APP/"console-contract.ts").read_text(encoding="utf-8"))

    def test_project_cards_show_stage_not_fabricated_percentages(self):
        self.assertIn('Etapa registrada',PROJECTS)
        self.assertIn('Indicador de posição, não de prontidão',PROJECTS)
        self.assertIn('className="projectMiniRail"',PROJECTS)
        self.assertNotIn('macroProgress',PROJECTS)
        self.assertNotIn('Progresso pelas 5 macroetapas',PROJECTS)
        self.assertIn('href="/projects/new"',PROJECTS)

    def test_portfolio_filters_only_project_records_without_mutation(self):
        for required in ('const shownProjects=d.projects.filter(project=>{',
                         'method="GET" role="search" aria-label="Filtrar produtos"',
                         'name="q"', 'name="status"',
                         'Nenhum produto corresponde aos filtros atuais',
                         'Os dados do Control Plane não foram alterados.',
                         'href="/projects">Limpar filtros'):
            with self.subTest(required=required):
                self.assertIn(required,PROJECTS)
        self.assertNotIn('onClick=',PROJECTS)

    def test_project_actions_are_conditional_and_all_security_surfaces_retained(self):
        self.assertIn('className="projectMoreActions"',PROJECT)
        self.assertIn('<summary>Mais opções</summary>',PROJECT)
        self.assertIn('humanActionNeeded',PROJECT)
        self.assertIn('variant={humanActionNeeded?"primary":"secondary"}',PROJECT)
        self.assertIn('className="readinessEvidence"',PROJECT)
        self.assertIn('className="projectTechnicalDetails projectIntegrations"',PROJECT)
        self.assertIn('open={integrationNeedsAttention}',PROJECT)
        for required in ('id="repository-setup"','id="product-readiness"',
                         'id="github-access"','id="preview-policy"','id="databases"',
                         'Reexecutar preflight','Conectar Supabase','Reconciliar projeto',
                         'Auditoria aprovada','Produto não pronto'):
            with self.subTest(required=required):
                self.assertIn(required,PROJECT)
        self.assertIn('Isso não comprova que o HEAD atual permanece igual nem libera produção',PROJECT)
        self.assertIn('A Factory não infere prontidão a partir de CI, Preview, release ou ausência de issues',PROJECT)

    def test_workspace_navigation_targets_exist_even_without_optional_project_records(self):
        for required in ('id:"project-control"', 'id:"workspace-canvas-title"',
                         'id:"technical-pendencies"', 'id:"preview-policy"',
                         'id:"project-history"', 'id:"project-integrations"',
                         'id="technical-pendencies"', 'id="project-history"',
                         'id="project-integrations"'):
            with self.subTest(required=required):
                self.assertIn(required,WORKSPACE_NAV if required.startswith('id:"') else PROJECT)
        self.assertIn('Requisitos formais não estão expostos neste inventário.',PROJECT)
        for required in ('IntersectionObserver', 'window.addEventListener("hashchange",syncHash)',
                         'aria-current={current===section.id?"location":undefined}',
                         'role="status" aria-live="polite"'):
            with self.subTest(required=required):
                self.assertIn(required,WORKSPACE_NAV)

    def test_intake_shows_prompt_first_without_duplicate_users_field(self):
        self.assertIn('className="intakeSteps"',NEW_PROJECT)
        self.assertIn('className="intakeSteps"',REVIEW)
        self.assertNotIn('className="gettingStarted"',NEW_PROJECT)
        self.assertNotIn('className="gettingStarted"',REVIEW)
        self.assertIn('className="intakeOptional"',INTAKE)
        self.assertIn('open={hasAdditionalContext}',INTAKE)
        self.assertIn('className="intakeSubmit"',INTAKE)
        self.assertEqual(INTAKE.count('name="users"'),1)
        self.assertIn('name="summary" rows={6} required',INTAKE)
        self.assertIn('name="name" required',INTAKE)
        self.assertIn('name="attachments" type="file" multiple',INTAKE)
        self.assertIn("Revisar e iniciar Descoberta",INTAKE)
        self.assertIn("Revisar e importar projeto",INTAKE)

    def test_responsive_navigation_does_not_hide_body_overflow(self):
        for required in ('.mobileQuickNav{display: none}',
                         '.mobileQuickNav{display:grid',
                         '.mobileNavBody{position:absolute',
                         '.topbar:not(.hasAttention){display: none}',
                         '.topbar.hasAttention{display:flex',
                         '.projectMiniRail{display:flex;flex-wrap:wrap',
                         '.navAdvancedToggle', 'min-height:44px',
                         'env(safe-area-inset-bottom)',
                         'overflow-wrap:anywhere'):
            with self.subTest(required=required):
                self.assertIn(required,CSS)
        self.assertNotIn('body{overflow-x:hidden',CSS)
        self.assertNotIn('html{overflow-x:hidden',CSS)
        self.assertIn('mobile horizontal overflow on',BROWSER)
        self.assertIn('unexpected primary navigation',BROWSER)
        self.assertIn('mobile quick navigation is incomplete',BROWSER)
        self.assertIn('mobile full menu overflow',BROWSER)
        self.assertIn('overview-mobile-menu.png',BROWSER)

    def test_command_center_is_navigation_only_and_keyboard_resilient(self):
        for required in ('const navigate=(href:string)=>{setOpen(false);router.push(href);}',
                         'if(!results.length)return;',
                         'event.key==="ArrowDown"',
                         'event.key==="ArrowUp"',
                         'event.key==="Enter"&&results[selectedIndex]',
                         'aria-modal="true"',
                         'aria-expanded={open}'):
            with self.subTest(required=required):
                self.assertIn(required,COMMAND_CENTER)
        self.assertIn('nenhum comando operacional é executado aqui',COMMAND_CENTER)

    def test_primary_areas_have_specific_loading_states(self):
        self.assertIn('kind==="loading"?"status":"alert"',STATE_SURFACE)
        self.assertIn('aria-live={kind==="loading"?"polite":"assertive"}',STATE_SURFACE)
        for route, title in (("projects","Carregando portfólio"),("queue","Carregando execução"),
                             ("gates","Carregando decisões"),("configuration","Carregando administração")):
            content=(APP/route/"loading.tsx").read_text(encoding="utf-8")
            with self.subTest(route=route):
                self.assertIn("ConsoleStateSurface",content)
                self.assertIn(title,content)

    def test_primary_areas_fail_closed_with_specific_unavailable_state(self):
        route_error=(APP/"route-error.tsx").read_text(encoding="utf-8")
        self.assertIn('console_route_render_failed',route_error)
        self.assertNotIn('error.message',route_error)
        for route, title in (("projects","O portfólio está indisponível"),("queue","A central de execução está indisponível"),
                             ("gates","A central de decisões está indisponível"),("configuration","A administração está indisponível")):
            content=(APP/route/"error.tsx").read_text(encoding="utf-8")
            with self.subTest(route=route):
                self.assertIn('RouteError',content)
                self.assertIn(title,content)


if __name__=="__main__":
    unittest.main()
