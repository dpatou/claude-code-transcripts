# Roadmap - Fonctionnalités envisagées

Ce document liste les fonctionnalités prévues pour améliorer la gestion multi-machine et le regroupement des sessions.

## Fonctionnalités implémentées

### `--merge` et `--prefix` (v0.5)

Permet de fusionner des archives depuis plusieurs machines.

```bash
claude-code-transcripts all -o /shared/archive --merge --prefix=laptop
```

---

## Fonctionnalités à implémenter

### 1. `--group-by` : Regroupement par repo GitHub

**Problème** : Avec des git worktrees, les sessions d'un même repo sont dispersées dans plusieurs dossiers de projet (basés sur le chemin absolu).

**Solution** : Option pour regrouper les sessions par repo GitHub au lieu du chemin filesystem.

```bash
claude-code-transcripts all --group-by repo    # Groupe par repo GitHub
claude-code-transcripts all --group-by path    # Comportement actuel (défaut)
claude-code-transcripts all --group-by auto    # Repo si disponible, sinon path
```

**Implémentation** :
- Utiliser `detect_github_repo()` existant (basé sur les outputs de `git push`)
- Ajouter détection depuis le `cwd` des messages (exécuter `git remote get-url origin`)

**PR-abilité** : ✅ Excellente - Utile pour beaucoup d'utilisateurs avec worktrees/monorepos

---

### 2. Fichiers sidecar `.claude-repo`

**Problème** : La détection du repo GitHub ne fonctionne que si un `git push` a été fait pendant la session.

**Solution** : Fichier sidecar créé par un hook Claude Code au démarrage de session.

**Hook Claude Code** (à configurer dans `~/.claude/settings.json`) :
```json
{
  "hooks": {
    "sessionStart": [{
      "command": "bash -c 'git remote get-url origin 2>/dev/null | sed \"s|.*github.com[:/]||;s|\\.git$||\"'",
      "output": "file:.claude-repo"
    }]
  }
}
```

**Implémentation** :
- `find_all_sessions()` lit le fichier `.claude-repo` si présent
- Stocke le repo dans les métadonnées de session
- Utilisé par `--group-by repo`

**PR-abilité** : ✅ Bonne - Opt-in, bien documenté

---

### 3. `--group-rules` : Regex sur le `cwd`

**Problème** : Pour les sessions sans repo ou avec worktrees supprimés, on veut pouvoir extraire un nom de groupe depuis le chemin `cwd`.

**Options d'implémentation** :

#### Option A : CLI simple (une seule règle)

```bash
claude-code-transcripts all --group-pattern "/worktrees/[^/]+/(.+)$" --group-replace "$1"
```

**Avantages** : Simple, pas de fichier de config
**Inconvénients** : Une seule règle possible

#### Option B : Fichier de configuration YAML

```yaml
# ~/.config/claude-code-transcripts/group-rules.yaml
rules:
  - pattern: "github\\.com[:/](.+?)(\\.git)?$"
    source: "git-remote"
    group: "$1"

  - pattern: "/worktrees/[^/]+/(.+)$"
    source: "cwd"
    group: "$1"

  - pattern: "/projects/([^/]+)"
    source: "cwd"
    group: "$1"

  - pattern: ".*"  # fallback
    source: "cwd"
    group: "unknown"
```

**Avantages** : Flexible, règles multiples avec priorité
**Inconvénients** : Plus complexe, nécessite fichier de config

#### Option C : Combinaison

- CLI simple pour cas basiques (`--group-pattern`)
- Fichier de config pour cas avancés (détecté automatiquement)

**PR-abilité** :
- Option A : ✅ Bonne
- Option B : ⚠️ Moyenne (risque de sur-engineering)
- Option C : ✅ Bonne (progressivité)

---

## Stratégie de PR

### Phase 1 : PRs "Quick wins" (haute acceptation)

1. `--group-by` avec détection repo basique
2. Support fichiers sidecar `.claude-repo`

### Phase 2 : PRs "Power users"

3. `--group-pattern` / `--group-replace` (version simple)

### Phase 3 : À garder en fork si refusé

4. Fichier de config YAML complet pour règles multiples

---

## Notes techniques

### Détection du repo GitHub

Actuellement dans `detect_github_repo()` :
- Regex sur output de `git push` : `github\.com/([a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+)/pull/new/`

À ajouter :
- Lecture du fichier `.claude-repo` sidecar
- Extraction depuis `cwd` + `git remote get-url origin` (si le dossier existe encore)

### Structure des données

Les sessions ont déjà ces champs :
```python
{
    "path": Path(...),
    "summary": "...",
    "mtime": float,
    "size": int,
    "prefix": "laptop" | None,  # Ajouté par --prefix
}
```

À ajouter pour `--group-by` :
```python
{
    # ... champs existants ...
    "repo": "owner/repo" | None,  # Repo GitHub détecté
    "group": "nom-du-groupe",     # Nom de groupe calculé
}
```
