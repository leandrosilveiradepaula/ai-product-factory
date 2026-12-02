from __future__ import annotations

from dataclasses import dataclass,replace
import hashlib
from datetime import datetime
import re
from typing import Protocol

from .change_set_store import ChangeSetBinding,SupabaseChangeSetStore
from .execution_worker import DirectExecutionItem,ImplementationArtifact,ImplementationProducer,ImplementationBlocked
from .github_rest import GitHubRestAdapter
from .impact_engine import SupabaseImpactEngine
from .work_unit_context import build_context_packet,enforce_write_scopes,redact_repository_text
from .provenance_replay import SupabaseProvenanceStore,build_run_provenance
from .commit_provenance import provenance_commit_message
from .pinned_nonproduction_target import PinnedNonproductionTarget
from .journey_governance_amendment import verify_scoped_governance_amendment,constrain_scoped_amendment
from .ci_repair_candidate_evidence import verify_existing_ci_repair_candidate
from .ci_typecheck_repair_diagnostics import verified_typecheck_repair_diagnostics
from .ci_repair_readonly_imports import resolve_verified_readonly_imports
from .ci_native_vitest_alias_repair import verified_native_vitest_alias_patch
from .verified_callsite_context import discover_verified_readonly_callers
from .verified_source_projection import verified_editable_projection
from .required_contract_context import declared_contract_paths, require_disjoint_contracts
from .generated_node_syntax import require_node_for_known_targets, verify_node_syntax


@dataclass(frozen=True)
class ChangeSetWorkResult:
    run_id:str
    change_set_id:str
    work_unit_id:str
    output_commit:str
    changed_files:tuple[str,...]
    base_commit:str
    branch:str


class ChangeSetBuilderWorker:
    _DISCOVERY_STOP={"application","implementation","remediation","coverage","regression","route","task","change","update","fix","feature","work"}
    _TEXT_EXTENSIONS=(".py",".ts",".tsx",".js",".jsx",".mjs",".cjs",".json",".sql",".md",".yaml",".yml",".toml")

    # No arbitrary root write scope is granted to an empty repository. Only
    # these structural locations can be created for the FIRST foundation wave,
    # and only when every requested scope has an explicit deterministic map.
    # No .github/, live .env, credentials, deployment or production paths.
    _GREENFIELD_EXISTING={"README.md","LICENSE","LICENSE.md",".gitignore","AGENTS.md","docs/codex/CURRENT_TASK.md"}
    _GREENFIELD_SCOPES={
        "application-foundation":(
            "package.json","package-lock.json","tsconfig.json",".gitignore",
            "src/**","app/**","tests/**","test/**",
        ),
        "database-migrations":("supabase/migrations/**","db/migrations/**","migrations/**"),
        "environment-template":("src/config/**","config/**"),
        "domain-shared":("src/domain/**","src/shared/**","src/lib/**"),
        # First-wave planning can describe these two narrower intents rather
        # than "domain-shared". They never grant paths beyond the existing
        # application-foundation allowlist, and remain bootstrap-only.
        "domain-contracts":("src/domain/**","src/shared/**"),
        "test-harness":("tests/**","test/**"),
    }

    @classmethod
    def _greenfield_scopes(cls,*,source:dict,all_paths:tuple[str,...],
                           assignment:dict)->tuple[str,...]|None:
        """Recognize only an empty-code first foundation wave from the plan.

        The original README is mandatory context; neither the model nor a
        semantic scope can invent broad repository access. Populated repos,
        arbitrary task keys, unrecognized scopes, and later waves remain
        subject to the strict repository-context discovery path.
        """
        if source.get("wave") != 1 or "README.md" not in all_paths:
            return None
        if not set(all_paths).issubset(cls._GREENFIELD_EXISTING):
            return None
        task_key=cls._tokens(source.get("plan_task_key"))
        if not (task_key & {"foundation","bootstrap","scaffold"}):
            return None
        requested=assignment.get("scope_keys")
        if not isinstance(requested,list) or not requested:
            return None
        if any(not isinstance(scope,str) or scope not in cls._GREENFIELD_SCOPES
               for scope in requested):
            return None
        if "application-foundation" not in requested:
            return None
        return tuple(dict.fromkeys(
            safe_path
            for key in requested
            for safe_path in cls._GREENFIELD_SCOPES[key]
        ))


    # These are structural namespaces, not unrestricted filesystem prefixes.
    # Project kind comes from the privileged Control Plane project record, not
    # a model answer or repository README. Unknown semantic keys remain blocked.
    _GREENFIELD_CONTINUATION_ROOTS={
        "auth":("src/auth","src/security/auth","src/interface/auth","src/integrations/identity-provider",
                "tests/auth","tests/session"),
        "authorization":("src/authorization","src/security/authorization","src/security/rbac",
                         "src/security/permissions","src/application/authorization",
                         "tests/authorization","tests/rbac"),
        "frontend-app":("app","src/app","src/ui","src/components","src/styles","tests/ui"),
        "design-system":("src/components/ui","src/styles","src/theme","app/globals.css",
                         "src/app/globals.css","tests/ui/design"),
        "navigation":("src/navigation","src/components/navigation","app/layout.tsx",
                      "src/app/layout.tsx","tests/ui/navigation"),
        "search":("src/search","src/application/search","tests/search"),
        "search-and-filters":("src/application/search","src/application/filters",
                              "src/interface/search","tests/search","tests/filters"),
        "openapi":("docs/openapi","openapi.yaml","openapi.json","src/interface/openapi",
                   "tests/openapi"),
        "webhooks":("src/integrations/webhooks","src/interface/webhooks",
                    "app/api/webhooks","tests/webhooks"),
        "outbox":("src/integrations/outbox","src/domain/outbox",
                  "src/application/outbox","tests/outbox"),
        "notifications":("src/notifications","src/application/notifications",
                         "tests/notifications"),
        "dashboards":("src/ui/dashboards","src/components/dashboard","app/dashboard",
                      "tests/ui/dashboards"),
        "exports":("src/export","src/application/exports","tests/exports"),
        "queues":("src/domain/queues","src/ui/queues","tests/queues"),
        "saved-views":("src/domain/saved-views","src/ui/saved-views","tests/saved-views"),
        "time-tracking":("src/domain/time-tracking","src/application/time-tracking",
                         "tests/time-tracking"),
        "data-lifecycle":("src/domain/data-lifecycle","src/application/data-lifecycle",
                          "tests/data-lifecycle"),
        "analytics-queries":("src/analytics","src/reporting/queries","tests/analytics"),
    }
    # Generic product capabilities are resolved to bounded architectural
    # namespaces. Unknown keys remain fail-closed; no repo-wide write grant.
    # This vocabulary is independent of any product/repository identifier.
    _GREENFIELD_CAPABILITY_ROOTS={
        "identity-and-rbac":("src/security/identity","src/security/rbac","src/domain/access-control","tests/security"),
        "tenant-persistence":("src/persistence/tenancy","src/domain/tenancy","tests/tenancy"),
        "audit-history":("src/domain/audit","src/persistence/audit","tests/audit"),
        "research-and-sources":("src/domain/research","src/domain/sources","tests/research"),
        "script-versioning":("src/domain/scripts","src/domain/versions","tests/scripts"),
        "narration-and-srt":("src/domain/narration","src/domain/subtitles","tests/narration"),
        "seo-and-thumbnail-brief":("src/domain/seo","src/domain/thumbnails","tests/seo"),
        "scene-map":("src/domain/scenes","src/domain/scene-map","tests/scenes"),
        "consistency-references":("src/domain/continuity","src/domain/references","tests/continuity"),
        "skill-rule-validation":("src/domain/rules","src/domain/validation","tests/rules"),
        "prompt-generation":("src/domain/prompts","src/application/prompts","tests/prompts"),
        "export-artifacts":("src/domain/exports","src/application/exports","tests/exports"),
        "provider-adapters":("src/integrations/providers","src/domain/providers","tests/providers"),
        "editorial-review":("src/domain/reviews","src/application/reviews","tests/reviews"),
        "quality-gates":("src/domain/quality","src/application/quality","tests/quality"),
        "error-recovery":("src/domain/recovery","src/application/recovery","tests/recovery"),
        "workspace-navigation":("src/ui/navigation","src/components/navigation","tests/ui/navigation"),
        "project-authoring-ui":("src/ui/projects","src/components/projects","tests/ui/projects"),
        "editorial-review-ui":("src/ui/reviews","src/components/reviews","tests/ui/reviews"),
        "storyboard-ui":("src/ui/storyboards","src/components/storyboards","tests/ui/storyboards"),
        "prompt-review-ui":("src/ui/prompts","src/components/prompts","tests/ui/prompts"),
        "export-ui":("src/ui/exports","src/components/exports","tests/ui/exports"),
        "end-to-end-workflow":("src/e2e","tests/e2e","src/application/workflows"),
    }
    _GREENFIELD_CONTINUATION_MIGRATIONS=("supabase/migrations","db/migrations","migrations")

    @staticmethod
    def _structural_scopes(*roots:str)->tuple[str,...]:
        result=[]
        for root in roots:
            if root.endswith((".ts",".tsx",".py",".sql",".json",".yaml",".yml",".css")):
                result.append(root)
            else:
                result.extend((f"{root}/**",f"{root}.ts",f"{root}.tsx",f"{root}.py"))
        return tuple(dict.fromkeys(result))

    @classmethod
    def _continuation_semantic_scopes(cls,scope:str,all_paths:tuple[str,...])->tuple[str,...]|None:
        """Map a declared semantic scope only to its bounded architectural namespace.

        Supports future product domains without granting src/**, repo root,
        .github/**, credentials, arbitrary deployment files, or unrecognized keys.
        Migration writes require evidence that a versioned migration root exists.
        """
        if not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*",scope) or len(scope)>64:
            return None
        migration_root=next((
            root for root in cls._GREENFIELD_CONTINUATION_MIGRATIONS
            if any(path.startswith(root+"/") for path in all_paths)
        ),None)
        if scope=="database-migrations":
            return (migration_root+"/**",) if migration_root else None
        if scope in ("rls-policies","storage-policies"):
            if not migration_root:
                return None
            roots=("tests/rls","tests/tenant-isolation") if scope=="rls-policies" else (
                "src/storage/policies","tests/storage",
            )
            return (migration_root+"/**",*cls._structural_scopes(*roots),
                    "tests/tenant-isolation.test.ts" if scope=="rls-policies"
                    else "tests/storage-policies.test.ts")
        if scope in cls._GREENFIELD_CONTINUATION_ROOTS:
            return cls._structural_scopes(*cls._GREENFIELD_CONTINUATION_ROOTS[scope])
        if scope in cls._GREENFIELD_CAPABILITY_ROOTS:
            return cls._structural_scopes(*cls._GREENFIELD_CAPABILITY_ROOTS[scope])
        for suffix,roots in (
            ("-domain",("src/domain","src/application","src/persistence","tests")),
            ("-ui",("src/ui","src/components","app","tests/ui")),
            ("-api",("src/interface/api","src/api","app/api","tests/api")),
            ("-services",("src/services","src/application","tests")),
            ("-jobs",("src/jobs","src/automation","tests/jobs")),
            ("-workspace",("src/ui","src/components","app","tests/ui")),
            ("-portal",("src/ui","src/components","app","tests/ui")),
            ("-layouts",("src/layouts","src/components/layouts","tests/ui")),
            ("-queries",("src/analytics","src/reporting","tests/analytics")),
        ):
            if scope.endswith(suffix):
                stem=scope[:-len(suffix)]
                if not stem:
                    return None
                branches=[f"{root}/{stem}" for root in roots]
                if scope=="tenant-domain":
                    branches.extend((
                        "src/domain/tenancy","src/application/tenancy",
                        "src/persistence/tenancy","tests/tenancy",
                    ))
                return cls._structural_scopes(*branches)
        return None

    @staticmethod
    def _has_greenfield_foundation(all_paths:tuple[str,...])->bool:
        return (
            "README.md" in all_paths
            and ("package.json" in all_paths or "pyproject.toml" in all_paths)
            and any(path.startswith("src/") for path in all_paths)
        )

    def __init__(self,*,github:GitHubRestAdapter,store:SupabaseChangeSetStore,producer:ImplementationProducer,
                 impact_engine:SupabaseImpactEngine|None=None,provenance:SupabaseProvenanceStore|None=None,
                 execution_route:str="direct")->None:
        self.github=github;self.store=store;self.producer=producer;self.impact_engine=impact_engine or SupabaseImpactEngine()
        self.provenance=provenance or SupabaseProvenanceStore();self.execution_route=execution_route

    @classmethod
    def _tokens(cls,value:object)->set[str]:
        parts=re.findall(r"[a-z0-9]+",str(value or "").lower())
        return {part for part in parts if len(part)>=3 and part not in cls._DISCOVERY_STOP}

    @staticmethod
    def _normalize_path(value:object)->str:
        return str(value or "").strip().replace("\\","/").removeprefix("./").strip("/")

    @classmethod
    def _is_test_scope(cls,value:str)->bool:
        tokens=cls._tokens(value)
        return bool(tokens & {"test","tests","teste","testes","testing","spec","specs","regression"})

    @classmethod
    def _bounded_file_scope(cls, raw:str, all_paths:tuple[str,...], *, allow_new_ui_root:bool=False, allow_new_e2e_root:bool=False)->tuple[str,str|None]|None:
        """Recognize an exact file plus optional conditional prose, never a prose path.

        A new file is allowed only in an already populated code directory. Neither
        a broad namespace nor a guessed SQL/migration/credential file is created.
        """
        match=re.fullmatch(
            r"(?P<path>(?:src|app|apps|packages|test|tests|docs)/[A-Za-z0-9_./()\-]+\.(?:tsx?|jsx?|py|md))"
            r"(?:\s+(?P<condition>(?:somente\s+se|se\s+necess[aá]rio|only\s+if|if\s+needed)\b.*))?",
            raw,flags=re.IGNORECASE,
        )
        if not match:
            return None
        path=match.group("path")
        segments=path.split("/")
        # Exact new test files directly inside an already populated test/ or
        # tests/ root are legitimate. They must never imply a wildcard grant.
        root_level_test=(len(segments)==2 and segments[0] in ("test","tests"))
        root_level_doc=(len(segments)==2 and segments[0]=="docs" and path.endswith(".md"))
        if ((len(segments)<3 and not root_level_test and not root_level_doc)
                or any(segment in ("",".","..") or segment.startswith(".") for segment in segments)
                or "//" in path or "/.github/" in path.lower()):
            return None
        if path not in all_paths:
            parent=path.rsplit("/",1)[0]
            # Documentation is a builder deliverable, not an arbitrary code
            # namespace. Allow a NEW exact .md file only under a populated
            # docs/ parent at this pinned commit; never a wildcard or a
            # new directory. Existing policy for new code/test files stays.
            exact_doc = (
                path.startswith("docs/") and path.endswith(".md")
                and any(existing.startswith(parent+"/") and existing.endswith(".md")
                        for existing in all_paths)
            )
            if not exact_doc and (
                not path.startswith(("src/","app/","apps/","packages/","test/","tests/"))
                or not path.endswith((".py",".ts",".tsx",".js",".jsx"))
            ):
                return None
            if not any(existing.startswith(parent+"/") for existing in all_paths):
                # Permit an explicitly named file inside exactly ONE new
                # directory, but only when its immediate parent namespace
                # already contains real files in the pinned commit. This
                # never expands an exact scope to a prefix or a sibling file.
                if len(parent.split("/")) < 3 and parent not in ("test","tests"):
                    # Only declared UI or E2E capability may authorize an exact
                    # file in a new src/components root. No prefix grant.
                    if not (allow_new_ui_root and parent=="src/components"
                            and path.endswith((".tsx",".ts"))
                            and any(p.startswith("src/") for p in all_paths)
                            or allow_new_e2e_root and parent=="src/e2e"
                            and path.endswith((".test.ts",".spec.ts",".test.tsx",".spec.tsx"))
                            and any(p.startswith("src/") for p in all_paths)):
                        return None
                existing_ancestor=parent.rsplit("/",1)[0]+"/"
                if not any(existing.startswith(existing_ancestor) for existing in all_paths):
                    return None
        return path,match.group("condition")

    @staticmethod
    def _new_versioned_migration(scope: str, paths: tuple[str, ...], assignment: dict,
                                 source: dict, base_commit: str) -> str | None:
        """Permit candidate authoring only in an explicit, populated SQL lane.

        No guessed directory, semantic remapping, production connection,
        migration execution or permission change is authorized here.
        """
        binding = source.get("journey_binding")
        caps = assignment.get("required_capabilities")
        if (not isinstance(binding, dict) or binding.get("binding_version") != 2
                or binding.get("journey_id") != source.get("journey_id")
                or binding.get("repository") != source.get("repository")
                or not re.fullmatch(r"[0-9a-f]{40}", base_commit)
                or not isinstance(caps, list) or "migration_authoring" not in caps
                or assignment.get("agent_role") != "development"
                or scope in paths):
            return None
        pattern = r"supabase/migrations/([0-9]{14})_[a-z0-9][a-z0-9_]{0,119}\.sql"
        match = re.fullmatch(pattern, scope)
        if match is None:
            return None
        try:
            datetime.strptime(match.group(1), "%Y%m%d%H%M%S")
        except ValueError:
            return None
        existing = [(m.group(1), p) for p in paths if (m := re.fullmatch(pattern, p))]
        if not existing or match.group(1) <= max(v for v, _ in existing):
            return None
        # Same timestamp under a different name is not an independent version.
        return max(existing)[1]

    @classmethod
    def _co_located_test_scopes(cls, paths:list[str], all_paths:tuple[str,...])->tuple[str,...]:
        """Bound test authorization to exact siblings of declared source files."""
        tests=[]
        for path in paths:
            if (not path.startswith(("src/","app/","apps/","packages/"))
                    or not path.endswith((".py",".ts",".tsx",".js",".jsx"))
                    or re.search(r"\.(?:test|spec)\.",path,re.IGNORECASE)):
                continue
            stem,ext=path.rsplit(".",1)
            candidates=[f"{stem}.test.{ext}",f"{stem}.spec.{ext}"]
            if ext=="py" and any(p.startswith("tests/") for p in all_paths):
                candidates.insert(0,"tests/test_"+stem.rsplit("/",1)[-1]+".py")
            existing=next((p for p in candidates if p in all_paths),None)
            target=existing or candidates[0]
            if target not in tests:
                tests.append(target)
            if len(tests)==3:
                break
        return tuple(tests)

    @classmethod
    def _governance_paths(cls,paths:tuple[str,...])->tuple[str,...]:
        preferred=("AGENTS.md","docs/codex/CURRENT_TASK.md")
        return tuple(path for path in preferred if path in paths)

    @classmethod
    def _score_path(cls,path:str,tokens:set[str])->int:
        lower=path.lower()
        score=0
        for token in tokens:
            if token in lower:
                score+=3 if f"/{token}/" in f"/{lower}/" else 1
        if score<=0:
            return 0
        if lower.endswith((".ts",".tsx",".js",".jsx",".py")):
            score+=1
        if lower.startswith(("docs/","documentation/")):
            score=max(1,score-1)
        return score

    def _resolved_repository_context(self,*,source:dict,base_commit:str)->tuple[dict,tuple[str,...]]:
        assignment=dict(source.get("assignment") if isinstance(source.get("assignment"),dict) else {})
        explicit=assignment.get("context_paths") if isinstance(assignment.get("context_paths"),list) else []
        all_paths=self.github.list_file_paths(ref=base_commit)
        governance=self._governance_paths(all_paths)
        declared=declared_contract_paths(source,all_paths)
        continuation=(
            source.get("project_kind")=="greenfield"
            and isinstance(source.get("wave"),int)
            and source["wave"]>=2
        )
        if continuation and not self._has_greenfield_foundation(all_paths):
            raise RuntimeError("greenfield continuation requires an existing, verified foundation")

        # Greenfield bootstrap: the README is the only existing source, so
        # keyword-ranked repository context would otherwise be empty. Require
        # the explicit foundation task + first wave + fully-known semantic
        # scope map before permitting narrowly bounded file creation.
        if not explicit and not declared:
            scaffold_scopes=self._greenfield_scopes(
                source=source,all_paths=all_paths,assignment=assignment,
            )
            if scaffold_scopes:
                context_paths=list(dict.fromkeys([*governance,"README.md"]))
                assignment["context_paths"]=context_paths
                assignment["scope_keys"]=list(scaffold_scopes)
                enriched=dict(source)
                enriched["assignment"]=assignment
                return enriched,tuple(context_paths)

        if explicit:
            context_paths=[self._normalize_path(path) for path in explicit]
        else:
            task=source.get("task") if isinstance(source.get("task"),dict) else {}
            raw_scopes=assignment.get("scope_keys") if isinstance(assignment.get("scope_keys"),list) else []
            tokens=set()
            for value in (
                source.get("plan_task_key"),task.get("title"),task.get("description"),
                " ".join(str(x) for x in (task.get("acceptance_criteria") or [])),
                " ".join(str(x) for x in raw_scopes),
            ):
                tokens.update(self._tokens(value))
            ranked=[
                (self._score_path(path,tokens),path)
                for path in all_paths
                if path.endswith(self._TEXT_EXTENSIONS) and path not in governance
            ]
            ranked=[row for row in ranked if row[0]>0]
            ranked.sort(key=lambda row:(-row[0],len(row[1]),row[1]))
            context_paths=[path for _,path in ranked[:8]]
            if not context_paths and continuation:
                # A new bounded feature may have no same-named files yet. Read
                # existing foundational code, not fabricated paths or metadata.
                context_paths=[
                    path for path in ("package.json","pyproject.toml","tsconfig.json","README.md")
                    if path in all_paths
                ]
                context_paths.extend(sorted(path for path in all_paths
                    if path.startswith("src/") and path.endswith(self._TEXT_EXTENSIONS))[:3])
            if not context_paths:
                context_paths=list(declared)
            if not context_paths:
                raise RuntimeError("repository context discovery found no relevant files; replan with explicit context_paths")

        raw_scopes=assignment.get("scope_keys") if isinstance(assignment.get("scope_keys"),list) else []
        normalized_scopes=[]
        precise_scopes=[]
        conditional_notes=[]
        migration_bases=[]
        migration_targets=[]
        existing_migrations=[]
        binding = source.get("journey_binding")
        # An existing version at the bound source is historical schema, not a
        # new candidate migration. This fence applies to ordinary V2 migration
        # authoring, not separately authenticated CI/security repair contexts.
        v2_migration_authoring = (
            source.get("project_kind") == "greenfield"
            and isinstance(binding, dict) and binding.get("binding_version") == 2
            and binding.get("journey_id") == source.get("journey_id")
            and isinstance(source.get("journey_id"), str)
            and binding.get("repository") == source.get("repository")
            and re.fullmatch(r"[0-9a-f]{40}", base_commit) is not None
            and assignment.get("agent_role") == "development"
            and isinstance(assignment.get("required_capabilities"), list)
            and "migration_authoring" in assignment["required_capabilities"]
            and not (isinstance(source.get("repair"), dict) and source["repair"].get("repair_kind"))
        )
        for raw in raw_scopes:
            literal=str(raw or "").strip().replace("\\","/")
            if literal.startswith("/") or literal.startswith("../") or ".." in literal.split("/"):
                raise PermissionError("planned write scope contains an unsafe path")
            scope=self._normalize_path(raw)
            if not scope:
                continue
            if (v2_migration_authoring and raw == scope and scope in all_paths
                    and re.fullmatch(r"supabase/migrations/[0-9]{14}_[a-z0-9][a-z0-9_]{0,119}\.sql", scope)):
                existing_migrations.append(scope)
                conditional_notes.append(
                    "Keep existing versioned migration " + scope + " unchanged. "
                    "Reuse its exact-source contract; only address verified gaps in the remaining "
                    "approved tests and documentation. If a schema gap actually requires a new "
                    "version, block for scoped replanning rather than rewrite historical SQL. "
                    "Do not infer application or deployment from source existence."
                )
                continue
            migration_base = self._new_versioned_migration(
                scope, all_paths, assignment, source, base_commit,
            ) if raw == scope else None
            if migration_base is not None:
                precise_scopes.append(scope)
                migration_bases.append(migration_base)
                migration_targets.append(scope)
                normalized_scopes.append(scope)
                conditional_notes.append(
                    "Author this exact new SQL migration as a candidate only; do not edit prior "
                    "versions, apply to hosted databases, expand access or bypass review: " + scope
                )
                continue
            exact=self._bounded_file_scope(
                scope,all_paths,allow_new_ui_root=(continuation and
                any(key in raw_scopes for key in (
                    "project-authoring-ui","workspace-navigation",
                    "editorial-review-ui","storyboard-ui","prompt-review-ui",
                    "export-ui"))),allow_new_e2e_root=(continuation and
                "end-to-end-workflow" in raw_scopes))
            if exact:
                scope,condition=exact
                precise_scopes.append(scope)
                if condition:
                    conditional_notes.append(
                        f"Conditional write: {scope} only if the task's stated condition "
                        f"is confirmed in the pinned repository evidence: {condition}"
                    )
            normalized_scopes.append(scope)
        exact_scope_context=[
            scope for scope in normalized_scopes
            if scope in all_paths and (scope.endswith(self._TEXT_EXTENSIONS) or scope.endswith(".sh"))
        ]

        # The scoped migration can be exercised through the existing isolated
        # SQL test entrypoint. Native App tokens lack workflow-write rights;
        # do not request wider credentials or ask the model to rewrite CI.
        # Only narrow the workflow scope when its existing psql invocation
        # of a scoped SQL test is actually visible at this exact base.
        readonly_migration_context=list(dict.fromkeys([*migration_bases,*existing_migrations]))
        if migration_targets or existing_migrations:
            test_paths = [p for p in normalized_scopes
                          if re.fullmatch(r"supabase/tests/[A-Za-z0-9_/-]+\.sql", p)
                          and p in all_paths]
            workflow_paths = [p for p in normalized_scopes
                              if re.fullmatch(r"\.github/workflows/[A-Za-z0-9_-]+\.ya?ml", p)
                              and p in all_paths]
            for workflow in workflow_paths:
                body = self.github.get_file_text(workflow, ref=base_commit)
                entrypoints = [p for p in test_paths
                               if any("psql" in line and re.search(
                                   r"(?:^|\s)-f\s+" + re.escape(p) + r"(?:\s|$)", line)
                                      for line in body.splitlines())]
                if not entrypoints:
                    raise PermissionError(
                        "migration CI requires a verified existing scoped SQL test entrypoint"
                    )
                normalized_scopes.remove(workflow)
                if workflow in precise_scopes:
                    precise_scopes.remove(workflow)
                readonly_migration_context.append(workflow)
                conditional_notes.append(
                    "Keep " + workflow + " unchanged. Its existing isolated PostgreSQL job "
                    "already invokes " + ", ".join(entrypoints) + ". Reuse that test "
                    "entrypoint and preserve all existing tests. Exercise the scoped migration "
                    "versions in order in the disposable database; add tests only for verified "
                    "gaps and verify atomic rollback/forward recovery. Do not apply migrations remotely."
                )
        required_context=list(dict.fromkeys(
            [*governance,*exact_scope_context,*readonly_migration_context,*declared]
        ))
        optional_context=[path for path in context_paths if path not in required_context]
        if len(required_context)>12:
            raise ValueError("too many required repository context paths")
        context_paths=[*required_context,*optional_context[:12-len(required_context)]]

        resolved_scopes=[]
        semantic_scopes=[]
        for scope in normalized_scopes:
            prefix=scope[:-3].rstrip("/") if scope.endswith("/**") else scope.rstrip("/")
            if continuation and scope==".":
                raise PermissionError("greenfield continuation cannot use repository-root write scope")
            if scope=="." or any(path==prefix or path.startswith(prefix+"/") for path in all_paths):
                resolved_scopes.append(scope)
            elif scope in precise_scopes:
                # The exact new file has a verified existing parent; never
                # substitute a different path merely because keywords match.
                resolved_scopes.append(scope)
            elif "/" in scope and scope.endswith(self._TEXT_EXTENSIONS):
                # A literal filename must NEVER be semantically remapped to
                # unrelated existing paths. Block before any model call if
                # its parent namespace is not verified in this exact tree.
                raise PermissionError("exact new-file scope lacks a verified populated parent: "+scope)
            elif "/" in scope and any(char.isspace() for char in scope):
                # An unverified conditional filename is still descriptive,
                # never a semantic request for a related existing file.
                raise RuntimeError("descriptive write scope requires an exact repository path")
            elif continuation:
                mapped=self._continuation_semantic_scopes(scope,all_paths)
                if not mapped:
                    raise RuntimeError(f"greenfield semantic scope is not safely mapped: {scope}")
                resolved_scopes.extend(mapped)
            else:
                semantic_scopes.append(scope)

        editable_context=[path for path in context_paths if path not in governance and path not in declared]
        for semantic in semantic_scopes:
            if self._is_test_scope(semantic):
                if any(ch.isspace() for ch in semantic) or self._tokens(semantic) & {"teste","testes"}:
                    # Natural-language test scopes must never become tests/**
                    # or arbitrary tests unrelated to the authorized code.
                    related=self._co_located_test_scopes(precise_scopes,all_paths)
                    if not related:
                        raise RuntimeError(
                            "descriptive test scope requires an exact related code file"
                        )
                    resolved_scopes.extend(related)
                    continue
                semantic_tokens=self._tokens(semantic)-{"test","tests","testing","spec","specs","regression"}
                test_matches=[
                    path for path in all_paths
                    if path not in declared
                    and ("test" in path.lower() or "spec" in path.lower())
                    and (not semantic_tokens or any(token in path.lower() for token in semantic_tokens))
                    and path.endswith(self._TEXT_EXTENSIONS)
                ]
                if test_matches:
                    resolved_scopes.extend(test_matches[:6])
                else:
                    conventional=next((root for root in ("test","tests") if any(path.startswith(root+"/") for path in all_paths)),None)
                    if conventional:
                        resolved_scopes.append(conventional+"/**")
                    else:
                        raise RuntimeError(f"semantic test scope could not be resolved safely: {semantic}")
            else:
                if any(ch.isspace() for ch in semantic):
                    raise RuntimeError("descriptive write scope requires an exact repository path")
                semantic_tokens=self._tokens(semantic)
                matches=[
                    path for path in editable_context
                    if not semantic_tokens or any(token in path.lower() for token in semantic_tokens)
                ]
                if not matches:
                    matches=editable_context[:1] if len(editable_context)==1 else []
                if not matches:
                    raise RuntimeError(f"semantic write scope could not be resolved safely: {semantic}")
                resolved_scopes.extend(matches)

        resolved_scopes=list(dict.fromkeys(resolved_scopes))
        if not resolved_scopes:
            raise PermissionError("work unit has no safely resolved write scopes")

        require_disjoint_contracts(declared,resolved_scopes)
        assignment["scope_keys"]=resolved_scopes
        enriched=dict(source)
        enriched["assignment"]=assignment
        enriched.pop("verified_new_file_paths", None)
        enriched["required_contract_context_paths"]=list(declared)
        conditional_notes.extend("Required complete exact-SHA read-only contract: "+path+"; use its actual interface and do not edit it." for path in declared)
        new_file_paths=[p for p in resolved_scopes if p in precise_scopes and p not in all_paths]
        if new_file_paths:
            enriched["verified_new_file_paths"]=new_file_paths
        if readonly_migration_context:
            enriched["verified_readonly_migration_context_paths"] = readonly_migration_context
        # A semantic call-site scope is an evidence requirement, not a grant
        # to edit callers. Verify the real call chain at the frozen SHA,
        # including readonly type/auth context, before invoking a paid model.
        verified_callers=discover_verified_readonly_callers(
            github=self.github,source=source,base_commit=base_commit,
            all_paths=all_paths,existing_paths=tuple(context_paths),
            limit=12-len(required_context),
        )
        # A callsite may become writable only through a precise work-unit
        # scope recorded by the approved plan, never through discovery.
        # Keeping it in both lists would incorrectly mark it read-only.
        readonly_callers=tuple(
            path for path in verified_callers if path not in resolved_scopes
        )
        if readonly_callers:
            selected=[*required_context,*readonly_callers]
            selected.extend(p for p in context_paths if p not in selected)
            context_paths=selected[:12]
        enriched["verified_readonly_callsite_paths"]=list(readonly_callers)
        # Exact native TypeScript failures may refer to a module outside the
        # allowed *write* files. Resolve the imported symbol against exports
        # in the real candidate tree and make the unique module READ ONLY.
        # Never widen scopes or fabricate an import path for the model.
        readonly_imports=resolve_verified_readonly_imports(
            github=self.github,source=enriched,
            base_commit=base_commit,all_paths=all_paths,
        )
        readonly_paths=list(dict.fromkeys(row.exported_from for row in readonly_imports))
        if readonly_paths:
            if len(required_context)+len(readonly_callers)+len(readonly_paths)>12:
                raise PermissionError("required CI repair import context exceeds safe file count")
            selected=[*required_context,*readonly_callers,*readonly_paths]
            selected.extend(p for p in context_paths if p not in selected)
            context_paths=selected[:12]
            enriched["ci_verified_readonly_import_paths"]=readonly_paths
            extra=[
                "Verified exact-SHA read-only TypeScript export: "
                +row.symbol+" is exported from "+row.exported_from
                +"; do not invent a module path or edit that dependency."
                for row in readonly_imports
            ]
        else:
            enriched["ci_verified_readonly_import_paths"]=[]
            extra=[]
        assignment["context_paths"]=context_paths
        if conditional_notes or extra:
            previous=enriched.get("constraints")
            enriched["constraints"]=[
                *(previous if isinstance(previous,list) else []),
                *conditional_notes,
                *extra,
            ]
        return enriched,tuple(context_paths)

    _MAX_SNAPSHOT_BYTES = 131072
    _MAX_OPTIONAL_CONTEXT_BYTES = 16384

    def _repository_snapshot_with_safety(
        self, *, source: dict, base_commit: str
    ) -> tuple[dict[str, str], frozenset[str]]:
        """Read the exact-SHA sources without exposing incomplete files as editable.

        Governance and explicitly named write targets must be complete. Other
        context is budgeted deterministically, with a read-only excerpt marker.
        Truncated or redacted files are never eligible for an output commit,
        even when a broader assigned write scope would otherwise allow them.
        """
        assignment = source.get("assignment") if isinstance(source.get("assignment"), dict) else {}
        requested = assignment.get("context_paths") if isinstance(assignment.get("context_paths"), list) else []
        scopes = assignment.get("scope_keys") if isinstance(assignment.get("scope_keys"), list) else []
        if len(requested) > 12:
            raise ValueError("too many repository context paths")
        paths = []
        for raw in requested:
            path = str(raw).strip().replace("\\", "/").removeprefix("./")
            if not path or path.startswith("/") or any(
                part in ("", ".", "..", ".git") for part in path.split("/")
            ):
                raise ValueError("invalid repository context path")
            if path not in paths:
                paths.append(path)
        exact_scopes = {
            str(raw).strip().replace("\\", "/").removeprefix("./")
            for raw in scopes if isinstance(raw, str)
        }
        governance = set(self._governance_paths(tuple(paths)))
        readonly = source.get("ci_verified_readonly_import_paths")
        if readonly is None:
            readonly=[]
        if (not isinstance(readonly,list) or len(readonly)>4
            or any(not isinstance(p,str) or p not in paths or p in exact_scopes
                   or p.startswith("/") or ".." in p.split("/")
                   for p in readonly)):
            raise PermissionError("invalid attested CI import read-only context")
        callsite=source.get("verified_readonly_callsite_paths")
        if callsite is None:
            callsite=[]
        if (not isinstance(callsite,list) or len(callsite)>9
            or any(not isinstance(p,str) or p not in paths or p in exact_scopes
                   or p.startswith("/") or ".." in p.split("/")
                   for p in callsite)):
            raise PermissionError("invalid pinned call-site read-only context")
        migration_context = source.get("verified_readonly_migration_context_paths", [])
        if (not isinstance(migration_context, list) or len(migration_context) > 6
                or any(not isinstance(p, str) or p not in paths or p in exact_scopes
                       for p in migration_context)):
            raise PermissionError("invalid pinned migration read-only context")
        contracts=source.get("required_contract_context_paths",[])
        if (not isinstance(contracts,list) or len(contracts)>4
                or any(not isinstance(p,str) or p not in paths for p in contracts)):
            raise PermissionError("invalid required read-only contract context")
        require_disjoint_contracts(contracts,scopes)
        required = (governance | (set(paths) & exact_scopes) | set(readonly)
                    | set(callsite) | set(migration_context) | set(contracts))
        ordered = [path for path in paths if path in required] + [
            path for path in paths if path not in required
        ]
        snapshot: dict[str, str] = {}
        unsafe: set[str] = set()
        # Receipts are minted only by reading the exact source here.
        source.pop("verified_source_projections", None)
        projections = []
        used_bytes = 0
        optional_left = len(ordered) - len(required)
        for path in ordered:
            try:
                original = self.github.get_file_text(path, ref=base_commit)
            except ValueError as exc:
                if "repository context file too large" in str(exc):
                    # Record the exact path and whether omission is allowed.
                    # Never include file content or secrets in the error.
                    if path in required:
                        raise ValueError(
                            "required repository context file too large: " + path
                        ) from exc
                # Optional context may be rejected by the provider before
                # the bounded excerpt logic runs. Required context stays
                # fail-closed, including governance and exact write targets.
                if path in required or "repository context file too large" not in str(exc):
                    raise
                unsafe.add(path)
                optional_left -= 1
                continue
            clean = redact_repository_text(original)
            if (clean != original and path in exact_scopes
                    and path not in governance and path not in readonly
                    and path not in callsite and path not in migration_context and path not in contracts):
                projection = verified_editable_projection(
                    repository=str(source.get("repository") or ""), path=path, original=original)
                if projection is not None:
                    clean, receipt = projection
                    projections.append(receipt)
                    # Treat the reviewed semantically equivalent projection as
                    # the editable base; any other redaction still blocks.
                    original = clean
            encoded = clean.encode("utf-8")
            if clean != original:
                unsafe.add(path)
                if path in readonly or path in callsite or path in migration_context or path in contracts:
                    raise PermissionError("verified read-only context contains redacted secret")
                if path in exact_scopes:
                    raise PermissionError(
                        "editable repository context contains redacted secret: " + path
                    )
            if path in contracts and (not clean.strip() or "[CONTEXT_EXCERPT" in clean or "[REDACTED_SECRET]" in clean or "[REDACTED_SUPABASE_SECRET_PREFIX]" in clean):
                raise PermissionError("required read-only contract source is incomplete: "+path)
            if path in required:
                if used_bytes + len(encoded) > self._MAX_SNAPSHOT_BYTES:
                    raise ValueError(
                        "complete required repository context exceeds safe budget; "
                        "replan with narrower exact write scopes"
                    )
                value = clean
            else:
                available = self._MAX_SNAPSHOT_BYTES - used_bytes
                allowance = min(
                    self._MAX_OPTIONAL_CONTEXT_BYTES,
                    available // optional_left if optional_left else 0,
                )
                optional_left -= 1
                if len(encoded) <= allowance:
                    value = clean
                else:
                    unsafe.add(path)
                    digest = hashlib.sha256(encoded).hexdigest()
                    marker = (
                        "\n[CONTEXT_EXCERPT path=" + path
                        + " sha256=" + digest + " original_bytes=" + str(len(encoded))
                        + "; INCOMPLETE READ-ONLY CONTEXT; full-file edits forbidden]\n"
                    )
                    marker_size = len(marker.encode("utf-8"))
                    if allowance <= marker_size:
                        # Context can be omitted, but must never exceed its
                        # shared budget or silently become writable.
                        continue
                    head_size = (allowance - marker_size) // 2
                    tail_size = allowance - marker_size - head_size
                    prefix = encoded[:head_size].decode("utf-8", errors="ignore")
                    suffix = encoded[-tail_size:].decode("utf-8", errors="ignore")
                    value = prefix + marker + suffix
            size = len(value.encode("utf-8"))
            if used_bytes + size > self._MAX_SNAPSHOT_BYTES:
                raise RuntimeError("repository context accounting exceeded safe budget")
            snapshot[path] = value
            used_bytes += size
        if projections:
            source["verified_source_projections"] = projections
        return snapshot, frozenset(unsafe)

    def _repository_snapshot(self, *, source: dict, base_commit: str) -> dict[str, str]:
        """Backward-compatible snapshot reader; execution uses the safety receipt."""
        return self._repository_snapshot_with_safety(
            source=source, base_commit=base_commit
        )[0]

    @staticmethod
    def _assert_snapshot_edit_safety(
        files: dict[str, str], unsafe_paths: frozenset[str]
    ) -> None:
        forbidden = sorted(set(files) & unsafe_paths)
        if forbidden:
            raise PermissionError(
                "implementation attempted to rewrite incomplete or redacted "
                "repository context: " + ", ".join(forbidden)
            )

    def execute(self,item:DirectExecutionItem)->ChangeSetWorkResult:
        if item.human_gate_required:
            raise PermissionError("task requires human approval before implementation")
        if not item.change_set_id or not item.work_unit_id:
            raise ValueError("Change Set identity is required")
        try:
            source=self.store.context_source(item.run_id)
            if source.get("project_key") != item.project_key or source.get("repository") != item.repository:
                raise PermissionError("work unit project/repository differs from claimed run")
            kind=source.get("project_kind")
            governance_proof=None
            journey_binding=source.get("journey_binding")
            if journey_binding is not None:
                from .journey_delivery_binding import JourneyBinding
                binding_v2=JourneyBinding.parse(journey_binding,
                    project_id=str(source.get("project_id") or item.project_id or ""),
                    request_id=str(source.get("request_id") or ""), repository=item.repository)
                if source.get("journey_id") != binding_v2.journey_id:
                    raise PermissionError("journey source identity mismatch")
                integration_branch=binding_v2.integration_branch
                observed_ref_sha=self.github.get_branch_sha(binding_v2.source_ref)
                if observed_ref_sha != binding_v2.source_commit:
                    governance_proof=verify_scoped_governance_amendment(
                        github=self.github,binding=binding_v2,
                        amendment=source.get("governance_amendment"),
                        change_set_id=item.change_set_id,observed_ref_sha=observed_ref_sha,
                    )
                    if (governance_proof["run_id"]!=item.run_id
                        or governance_proof["work_unit_id"]!=item.work_unit_id):
                        raise PermissionError("V2 governance amendment does not belong to claimed work unit")
                elif source.get("governance_amendment") is not None:
                    raise PermissionError("stale V2 governance amendment receipt")
                verified_source=binding_v2.source_commit
            else:
                integration_branch=f"factory/change-set-{item.change_set_id[:8]}"
            # Project kind is read from the privileged Control Plane record,
            # never inferred from a task prompt. A platform is an existing
            # populated product with a protected production main; it is NOT
            # the imported-project pinned-preview lane.
            if journey_binding is None and kind=="existing":
                target=PinnedNonproductionTarget.parse(
                    source.get("delivery_target"),repository=item.repository
                )
                target.verify(self.github)
                verified_source=target.sha
            elif journey_binding is None and kind=="platform":
                if source.get("delivery_target") not in (None,{}):
                    raise PermissionError("platform cannot use an imported-project delivery target")
                verified_source=self.github.get_branch_sha("main")
                if not isinstance(verified_source,str) or not re.fullmatch(r"[0-9a-f]{40}",verified_source):
                    raise PermissionError("platform main requires a verified exact SHA")
            elif journey_binding is None and kind in (None,"","greenfield"):
                verified_source=self.github.get_branch_sha("main")
            elif journey_binding is None:
                raise PermissionError("unrecognized project kind")
            frozen_source=self.store.frozen_source_commit(item.change_set_id)
            if kind in ("existing","platform") and frozen_source and frozen_source != verified_source:
                raise PermissionError("frozen Change Set source differs from verified candidate")
            source_commit=frozen_source or verified_source
            binding=self.store.bind_source(
                run_id=item.run_id,source_commit=source_commit,
                integration_branch=integration_branch,work_branch=item.branch,
            )
            self.github.ensure_branch_at_sha(item.branch,binding.base_commit)
            # The imported-project repin proves the original Preview source;
            # a CI repair is on a newer Factory candidate in the same Change
            # Set. Verify that candidate against its LIVE GitHub PR/branch.
            ci_repair_evidence=verify_existing_ci_repair_candidate(
                source=source,base_commit=binding.base_commit,
                integration_branch=integration_branch,github=self.github,
            )
            ci_typecheck_diagnostics=()
            if ci_repair_evidence is not None:
                repair=source.get("repair")
                persisted_failures=repair.get("failures") if isinstance(repair,dict) else []
                if isinstance(persisted_failures,list) and any(
                    isinstance(f,dict) and f.get("name")=="native-ci/typescript"
                    for f in persisted_failures
                ):
                    ci_typecheck_diagnostics=verified_typecheck_repair_diagnostics(
                        source=source,
                        failures=self.github.get_failed_checks(
                            ci_repair_evidence["pr_number"],
                            expected_head_sha=ci_repair_evidence["candidate_commit"],
                        ),
                    )
            impact=self.impact_engine.analyze_run(
                project_key=item.project_key,task_id=item.task_id,run_id=item.run_id,change_set_id=item.change_set_id
            )
            source=self.store.context_source(item.run_id)
            if governance_proof is not None:
                if source.get("governance_amendment")!={
                    key:governance_proof[key] for key in (
                        "version","pr_number","issue_number","source_commit","merge_commit",
                        "journey_id","request_id","change_set_id","run_id","work_unit_id",
                    ) if key in governance_proof
                }:
                    # Version is a fixed capability, not a field inferred from PR data.
                    raise PermissionError("V2 governance recovery receipt changed after binding")
                if self.github.get_branch_sha(binding_v2.source_ref)!=governance_proof["merge_commit"]:
                    raise PermissionError("V2 governance amendment ref drift")
                source=constrain_scoped_amendment(
                    source=source,proof=governance_proof,
                    run_id=item.run_id,work_unit_id=item.work_unit_id,
                )
            if ci_repair_evidence is not None:
                repair=source.get("repair")
                if (not isinstance(repair,dict)
                    or repair.get("repair_kind")!="ci"
                    or repair.get("candidate_commit")!=ci_repair_evidence["candidate_commit"]
                    or repair.get("repair_request_id")!=ci_repair_evidence["repair_request_id"]
                    or repair.get("pr_number")!=ci_repair_evidence["pr_number"]
                    or repair.get("branch")!=ci_repair_evidence["integration_branch"]
                    or repair.get("deterministic_only",False)!=ci_repair_evidence.get("deterministic_only",False)):
                    raise PermissionError("CI repair context changed after live PR verification")
                source={**source,"ci_repair_evidence":ci_repair_evidence}
                if ci_typecheck_diagnostics:
                    enriched_repair=dict(repair)
                    enriched_repair["verified_typecheck_diagnostics"]=list(ci_typecheck_diagnostics)
                    source["repair"]=enriched_repair
            source,_=self._resolved_repository_context(source=source,base_commit=binding.base_commit)
            snapshot,unsafe_context_paths=self._repository_snapshot_with_safety(
                source=source,base_commit=binding.base_commit,
            )
            if not snapshot:
                raise RuntimeError("repository context preflight produced an empty snapshot")
            if unsafe_context_paths:
                source=dict(source)
                source["constraints"]=[
                    *(source.get("constraints") if isinstance(source.get("constraints"),list) else []),
                    "Repository context excerpts and redacted files are read-only; "
                    "rewriting these paths will be rejected before commit.",
                ]
            packet=build_context_packet(
                source=source,impact=impact.as_context(),base_commit=binding.base_commit,branch=item.branch,
                repository_snapshot=snapshot,
            )
            self.store.record_context(run_id=item.run_id,packet_hash=packet.sha256,packet=packet.as_dict())
            provenance=build_run_provenance(
                run_id=item.run_id,project_key=item.project_key,route=self.execution_route,
                agent_key=str(source.get("agent_key") or "") or None,context_packet=packet.as_dict(),
                team_plan={"version":source.get("team_plan_version")} if source.get("team_plan_version") is not None else None,
                project_manifest=source.get("project_manifest") if isinstance(source.get("project_manifest"),dict) else {},
                candidate_commit=binding.base_commit,
            )
            self.provenance.record(run_id=item.run_id,snapshot=provenance)
            write_scopes=tuple(packet.payload["repository"]["write_scopes"])
            require_node_for_known_targets(snapshot,write_scopes)
            item=replace(
                item,impact_context=impact.as_context(),base_commit=binding.base_commit,
                context_packet=packet.as_dict(),write_scopes=write_scopes,
            )
            # Exact GitHub job + SHA + frozen write scope can authorize a
            # deterministic import fix, never a new model/paid attempt.
            deterministic_files=verified_native_vitest_alias_patch(
                github=self.github,source=source,base_commit=binding.base_commit,
                repository=item.repository,write_scopes=write_scopes,
            )
            # The exceptional exhausted CRM209 request is never permitted to
            # fall back to paid generation if GitHub evidence disappears.
            repair=source.get("repair")
            if (isinstance(repair,dict) and repair.get("deterministic_only") is True
                and deterministic_files is None):
                raise PermissionError("deterministic-only CI repair was not independently verified")
            self.store.set_repair_status(run_id=item.run_id,status="running")
        except Exception as exc:
            self.store.block_work_unit(
                run_id=item.run_id,
                reason=f"{type(exc).__name__}: {str(exc)}",
                blocker_type="implementation_preflight_error",
            )
            raise
        try:
            if deterministic_files is not None:
                artifact=ImplementationArtifact(
                    plan_markdown="Verified native CI import resolution in approved exact test file.",
                    files=deterministic_files,
                    commit_message="fix(ci): resolve exact Vitest test import without model",
                    pr_title="Resolve verified Vitest alias import",
                    pr_body="Deterministic exact-SHA, exact-job CI repair; no new scopes or paid model.",
                )
            else:
                artifact=self.producer.produce(item)
        except Exception as exc:
            self.store.block_work_unit(
                run_id=item.run_id,
                reason=f"{type(exc).__name__}: {str(exc)}",
                blocker_type="implementation_producer_error",
            )
            raise
        if artifact.blocked_reason:
            if artifact.decision_needed is not None:
                from .v2_material_decision import validated_material_decision
                try:
                    decision=validated_material_decision(
                        artifact.decision_needed,
                        source=source, snapshot=snapshot,
                        blocked_reason=artifact.blocked_reason,
                    )
                    self.store.open_v2_material_decision_gate(
                        run_id=item.run_id, decision=decision,
                    )
                except Exception:
                    # Missing migration, forged quotation, or unavailable DB
                    # can never leave a paid worker leased or running.
                    self.store.block_work_unit(
                        run_id=item.run_id,
                        reason=artifact.blocked_reason,
                        blocker_type="repository_governance",
                    )
                    raise
            else:
                self.store.block_work_unit(
                    run_id=item.run_id,
                    reason=artifact.blocked_reason,
                    blocker_type="repository_governance",
                )
            raise ImplementationBlocked(artifact.blocked_reason)
        if not artifact.files:
            self.store.block_work_unit(
                run_id=item.run_id,
                reason="implementation producer returned no files",
                blocker_type="implementation_producer_error",
            )
            raise ValueError("implementation producer returned no files")
        try:
            self._assert_snapshot_edit_safety(artifact.files,unsafe_context_paths)
            enforce_write_scopes(artifact.files.keys(),write_scopes)
        except (PermissionError, ValueError) as exc:
            # A model-produced patch outside the approved frozen-plan scopes
            # must never be committed or left silently leased/running.
            self.store.block_work_unit(
                run_id=item.run_id,
                reason=f"{type(exc).__name__}: {str(exc)}",
                blocker_type="repository_governance",
            )
            raise
        try:
            verify_node_syntax(artifact.files,snapshot)
        except (ValueError, RuntimeError) as exc:
            self.store.block_work_unit(run_id=item.run_id,reason=str(exc),blocker_type="implementation_producer_error")
            raise
        if governance_proof is not None:
            try:
                if self.github.get_branch_sha(binding_v2.source_ref)!=governance_proof["merge_commit"]:
                    raise PermissionError("V2 governance amendment moved before implementation commit")
            except Exception as exc:
                self.store.block_work_unit(
                    run_id=item.run_id,reason=f"{type(exc).__name__}: {exc}",
                    blocker_type="repository_governance",
                )
                raise
        commit_message=provenance_commit_message(artifact.commit_message,{
            "Factory-Run":item.run_id,
            "Factory-Change-Set":binding.change_set_id,
            "Factory-Work-Unit":binding.work_unit_id,
            "Factory-Agent":str(source.get("agent_key") or "unknown"),
            "Factory-Context-SHA256":packet.sha256,
        })
        output=self.github.commit_files(item.branch,artifact.files,message=commit_message)
        self.store.complete_work_unit(
            run_id=item.run_id,output_commit=output,changed_files=tuple(sorted(artifact.files)),
        )
        return ChangeSetWorkResult(
            run_id=item.run_id,change_set_id=binding.change_set_id,work_unit_id=binding.work_unit_id,
            output_commit=output,changed_files=tuple(sorted(artifact.files)),base_commit=binding.base_commit,branch=item.branch,
        )
