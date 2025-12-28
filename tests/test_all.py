"""Tests for batch conversion functionality."""

import tempfile
from pathlib import Path

import pytest
from click.testing import CliRunner

from claude_code_transcripts import (
    cli,
    detect_github_repo,
    find_all_sessions,
    get_project_display_name,
    generate_batch_html,
)


@pytest.fixture
def mock_projects_dir():
    """Create a mock ~/.claude/projects structure with test sessions."""
    with tempfile.TemporaryDirectory() as tmpdir:
        projects_dir = Path(tmpdir)

        # Create project-a with 2 sessions
        project_a = projects_dir / "-home-user-projects-project-a"
        project_a.mkdir(parents=True)

        session_a1 = project_a / "abc123.jsonl"
        session_a1.write_text(
            '{"type": "user", "timestamp": "2025-01-01T10:00:00.000Z", "message": {"role": "user", "content": "Hello from project A"}}\n'
            '{"type": "assistant", "timestamp": "2025-01-01T10:00:05.000Z", "message": {"role": "assistant", "content": [{"type": "text", "text": "Hi there!"}]}}\n'
        )

        session_a2 = project_a / "def456.jsonl"
        session_a2.write_text(
            '{"type": "user", "timestamp": "2025-01-02T10:00:00.000Z", "message": {"role": "user", "content": "Second session in project A"}}\n'
            '{"type": "assistant", "timestamp": "2025-01-02T10:00:05.000Z", "message": {"role": "assistant", "content": [{"type": "text", "text": "Got it!"}]}}\n'
        )

        # Create an agent file (should be skipped by default)
        agent_a = project_a / "agent-xyz789.jsonl"
        agent_a.write_text(
            '{"type": "user", "timestamp": "2025-01-03T10:00:00.000Z", "message": {"role": "user", "content": "Agent session"}}\n'
        )

        # Create project-b with 1 session
        project_b = projects_dir / "-home-user-projects-project-b"
        project_b.mkdir(parents=True)

        session_b1 = project_b / "ghi789.jsonl"
        session_b1.write_text(
            '{"type": "user", "timestamp": "2025-01-04T10:00:00.000Z", "message": {"role": "user", "content": "Hello from project B"}}\n'
            '{"type": "assistant", "timestamp": "2025-01-04T10:00:05.000Z", "message": {"role": "assistant", "content": [{"type": "text", "text": "Welcome!"}]}}\n'
        )

        # Create empty/warmup session (should be skipped)
        warmup = project_b / "warmup123.jsonl"
        warmup.write_text(
            '{"type": "user", "timestamp": "2025-01-05T10:00:00.000Z", "message": {"role": "user", "content": "warmup"}}\n'
        )

        yield projects_dir


@pytest.fixture
def output_dir():
    """Create a temporary output directory."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


class TestGetProjectDisplayName:
    """Tests for get_project_display_name function."""

    def test_extracts_project_name_from_path(self):
        """Test extracting readable project name from encoded path."""
        assert get_project_display_name("-home-user-projects-myproject") == "myproject"

    def test_handles_nested_paths(self):
        """Test handling nested project paths."""
        assert get_project_display_name("-home-user-code-apps-webapp") == "apps-webapp"

    def test_handles_windows_style_paths(self):
        """Test handling Windows-style encoded paths."""
        assert get_project_display_name("-mnt-c-Users-name-Projects-app") == "app"

    def test_handles_simple_name(self):
        """Test handling already simple names."""
        assert get_project_display_name("simple-project") == "simple-project"


class TestFindAllSessions:
    """Tests for find_all_sessions function."""

    def test_finds_sessions_grouped_by_project(self, mock_projects_dir):
        """Test that sessions are found and grouped by project."""
        result = find_all_sessions(mock_projects_dir)

        # Should have 2 projects
        assert len(result) == 2

        # Check project names are extracted
        project_names = [p["name"] for p in result]
        assert "project-a" in project_names
        assert "project-b" in project_names

    def test_excludes_agent_files_by_default(self, mock_projects_dir):
        """Test that agent-* files are excluded by default."""
        result = find_all_sessions(mock_projects_dir)

        # Find project-a
        project_a = next(p for p in result if p["name"] == "project-a")

        # Should have 2 sessions (not 3, agent excluded)
        assert len(project_a["sessions"]) == 2

        # No session should be an agent file
        for session in project_a["sessions"]:
            assert not session["path"].name.startswith("agent-")

    def test_includes_agent_files_when_requested(self, mock_projects_dir):
        """Test that agent-* files can be included."""
        result = find_all_sessions(mock_projects_dir, include_agents=True)

        # Find project-a
        project_a = next(p for p in result if p["name"] == "project-a")

        # Should have 3 sessions (including agent)
        assert len(project_a["sessions"]) == 3

    def test_excludes_warmup_sessions(self, mock_projects_dir):
        """Test that warmup sessions are excluded."""
        result = find_all_sessions(mock_projects_dir)

        # Find project-b
        project_b = next(p for p in result if p["name"] == "project-b")

        # Should have 1 session (warmup excluded)
        assert len(project_b["sessions"]) == 1

    def test_sessions_sorted_by_date(self, mock_projects_dir):
        """Test that sessions within a project are sorted by modification time."""
        result = find_all_sessions(mock_projects_dir)

        for project in result:
            sessions = project["sessions"]
            if len(sessions) > 1:
                # Check descending order (most recent first)
                for i in range(len(sessions) - 1):
                    assert sessions[i]["mtime"] >= sessions[i + 1]["mtime"]

    def test_returns_empty_for_nonexistent_folder(self):
        """Test handling of non-existent folder."""
        result = find_all_sessions(Path("/nonexistent/path"))
        assert result == []

    def test_session_includes_summary(self, mock_projects_dir):
        """Test that sessions include summary text."""
        result = find_all_sessions(mock_projects_dir)

        project_a = next(p for p in result if p["name"] == "project-a")

        for session in project_a["sessions"]:
            assert "summary" in session
            assert session["summary"] != "(no summary)"


class TestGenerateBatchHtml:
    """Tests for generate_batch_html function."""

    def test_creates_output_directory(self, mock_projects_dir, output_dir):
        """Test that output directory is created."""
        generate_batch_html(mock_projects_dir, output_dir)
        assert output_dir.exists()

    def test_creates_master_index(self, mock_projects_dir, output_dir):
        """Test that master index.html is created."""
        generate_batch_html(mock_projects_dir, output_dir)
        assert (output_dir / "index.html").exists()

    def test_creates_project_directories(self, mock_projects_dir, output_dir):
        """Test that project directories are created."""
        generate_batch_html(mock_projects_dir, output_dir)

        assert (output_dir / "project-a").exists()
        assert (output_dir / "project-b").exists()

    def test_creates_project_indexes(self, mock_projects_dir, output_dir):
        """Test that project index.html files are created."""
        generate_batch_html(mock_projects_dir, output_dir)

        assert (output_dir / "project-a" / "index.html").exists()
        assert (output_dir / "project-b" / "index.html").exists()

    def test_creates_session_directories(self, mock_projects_dir, output_dir):
        """Test that session directories are created with transcripts."""
        generate_batch_html(mock_projects_dir, output_dir)

        # Check project-a has session directories
        project_a_dir = output_dir / "project-a"
        session_dirs = [d for d in project_a_dir.iterdir() if d.is_dir()]
        assert len(session_dirs) == 2

        # Each session directory should have an index.html
        for session_dir in session_dirs:
            assert (session_dir / "index.html").exists()

    def test_master_index_lists_all_projects(self, mock_projects_dir, output_dir):
        """Test that master index lists all projects."""
        generate_batch_html(mock_projects_dir, output_dir)

        index_html = (output_dir / "index.html").read_text()
        assert "project-a" in index_html
        assert "project-b" in index_html

    def test_master_index_shows_session_counts(self, mock_projects_dir, output_dir):
        """Test that master index shows session counts per project."""
        generate_batch_html(mock_projects_dir, output_dir)

        index_html = (output_dir / "index.html").read_text()
        # project-a has 2 sessions, project-b has 1
        assert "2 sessions" in index_html or "2 session" in index_html
        assert "1 session" in index_html

    def test_project_index_lists_sessions(self, mock_projects_dir, output_dir):
        """Test that project index lists all sessions."""
        generate_batch_html(mock_projects_dir, output_dir)

        project_a_index = (output_dir / "project-a" / "index.html").read_text()
        # Should contain links to session directories
        assert "abc123" in project_a_index
        assert "def456" in project_a_index

    def test_returns_statistics(self, mock_projects_dir, output_dir):
        """Test that batch generation returns statistics."""
        stats = generate_batch_html(mock_projects_dir, output_dir)

        assert stats["total_projects"] == 2
        assert stats["total_sessions"] == 3  # 2 + 1
        assert stats["failed_sessions"] == []
        assert "output_dir" in stats

    def test_progress_callback_called(self, mock_projects_dir, output_dir):
        """Test that progress callback is called for each session."""
        progress_calls = []

        def on_progress(project_name, session_name, current, total):
            progress_calls.append((project_name, session_name, current, total))

        generate_batch_html(
            mock_projects_dir, output_dir, progress_callback=on_progress
        )

        # Should be called for each session (3 total)
        assert len(progress_calls) == 3
        # Last call should have current == total
        assert progress_calls[-1][2] == progress_calls[-1][3]

    def test_handles_failed_session_gracefully(self, output_dir):
        """Test that failed session conversion doesn't crash the batch."""
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmpdir:
            projects_dir = Path(tmpdir)

            # Create a project with 2 sessions
            project = projects_dir / "-home-user-projects-test"
            project.mkdir(parents=True)

            # Session 1
            session1 = project / "session1.jsonl"
            session1.write_text(
                '{"type": "user", "timestamp": "2025-01-01T10:00:00.000Z", "message": {"role": "user", "content": "Hello from session 1"}}\n'
            )

            # Session 2
            session2 = project / "session2.jsonl"
            session2.write_text(
                '{"type": "user", "timestamp": "2025-01-02T10:00:00.000Z", "message": {"role": "user", "content": "Hello from session 2"}}\n'
            )

            # Patch generate_html to fail on one specific session
            original_generate_html = __import__("claude_code_transcripts").generate_html

            def mock_generate_html(json_path, output_dir, github_repo=None):
                if "session1" in str(json_path):
                    raise RuntimeError("Simulated failure")
                return original_generate_html(json_path, output_dir, github_repo)

            with patch(
                "claude_code_transcripts.generate_html", side_effect=mock_generate_html
            ):
                stats = generate_batch_html(projects_dir, output_dir)

            # Should have processed session2 successfully
            assert stats["total_sessions"] == 1
            # Should have recorded session1 as failed
            assert len(stats["failed_sessions"]) == 1
            assert "session1" in stats["failed_sessions"][0]["session"]
            assert "Simulated failure" in stats["failed_sessions"][0]["error"]


class TestAllCommand:
    """Tests for the all CLI command."""

    def test_all_command_exists(self):
        """Test that all command is registered."""
        runner = CliRunner()
        result = runner.invoke(cli, ["all", "--help"])
        assert result.exit_code == 0
        assert "all" in result.output.lower() or "convert" in result.output.lower()

    def test_all_dry_run(self, mock_projects_dir, output_dir):
        """Test dry-run mode shows what would be converted."""
        runner = CliRunner()
        result = runner.invoke(
            cli,
            [
                "all",
                "--source",
                str(mock_projects_dir),
                "--output",
                str(output_dir),
                "--dry-run",
            ],
        )

        assert result.exit_code == 0
        assert "project-a" in result.output
        assert "project-b" in result.output
        # Dry run should not create files
        assert not (output_dir / "index.html").exists()

    def test_all_creates_archive(self, mock_projects_dir, output_dir):
        """Test all command creates full archive."""
        runner = CliRunner()
        result = runner.invoke(
            cli,
            [
                "all",
                "--source",
                str(mock_projects_dir),
                "--output",
                str(output_dir),
            ],
        )

        assert result.exit_code == 0
        assert (output_dir / "index.html").exists()

    def test_all_include_agents_flag(self, mock_projects_dir, output_dir):
        """Test --include-agents flag includes agent sessions."""
        runner = CliRunner()
        result = runner.invoke(
            cli,
            [
                "all",
                "--source",
                str(mock_projects_dir),
                "--output",
                str(output_dir),
                "--include-agents",
            ],
        )

        assert result.exit_code == 0
        # Should have agent directory in project-a
        project_a_dir = output_dir / "project-a"
        session_dirs = [d for d in project_a_dir.iterdir() if d.is_dir()]
        assert len(session_dirs) == 3  # 2 regular + 1 agent

    def test_all_quiet_flag(self, mock_projects_dir, output_dir):
        """Test --quiet flag suppresses non-error output."""
        runner = CliRunner()
        result = runner.invoke(
            cli,
            [
                "all",
                "--source",
                str(mock_projects_dir),
                "--output",
                str(output_dir),
                "--quiet",
            ],
        )

        assert result.exit_code == 0
        # Should create the archive
        assert (output_dir / "index.html").exists()
        # Output should be minimal (no progress messages)
        assert "Scanning" not in result.output
        assert "Processed" not in result.output
        assert "Generating" not in result.output

    def test_all_quiet_with_dry_run(self, mock_projects_dir, output_dir):
        """Test --quiet flag works with --dry-run."""
        runner = CliRunner()
        result = runner.invoke(
            cli,
            [
                "all",
                "--source",
                str(mock_projects_dir),
                "--output",
                str(output_dir),
                "--dry-run",
                "--quiet",
            ],
        )

        assert result.exit_code == 0
        # Dry run with quiet should produce no output
        assert "Dry run" not in result.output
        assert "project-a" not in result.output
        # Should not create any files
        assert not (output_dir / "index.html").exists()


@pytest.fixture
def mock_projects_with_repos():
    """Create a mock projects structure with GitHub repo info in git push output."""
    import json

    with tempfile.TemporaryDirectory() as tmpdir:
        projects_dir = Path(tmpdir)

        # Create project-a (worktree 1) with repo detected
        project_a = projects_dir / "-home-user-worktrees-feature-x-myapp"
        project_a.mkdir(parents=True)

        # Session with git push output containing repo URL
        session_a1 = project_a / "abc123.jsonl"
        session_a1.write_text(
            json.dumps(
                {
                    "type": "user",
                    "timestamp": "2025-01-01T10:00:00.000Z",
                    "message": {"role": "user", "content": "Push to repo"},
                }
            )
            + "\n"
            + json.dumps(
                {
                    "type": "assistant",
                    "timestamp": "2025-01-01T10:00:05.000Z",
                    "message": {
                        "role": "assistant",
                        "content": [
                            {
                                "type": "tool_result",
                                "content": "remote: Create a pull request at https://github.com/owner/myapp/pull/new/feature-x",
                            }
                        ],
                    },
                }
            )
            + "\n"
        )

        # Create project-b (worktree 2 of same repo)
        project_b = projects_dir / "-home-user-worktrees-feature-y-myapp"
        project_b.mkdir(parents=True)

        session_b1 = project_b / "def456.jsonl"
        session_b1.write_text(
            json.dumps(
                {
                    "type": "user",
                    "timestamp": "2025-01-02T10:00:00.000Z",
                    "message": {"role": "user", "content": "Another push"},
                }
            )
            + "\n"
            + json.dumps(
                {
                    "type": "assistant",
                    "timestamp": "2025-01-02T10:00:05.000Z",
                    "message": {
                        "role": "assistant",
                        "content": [
                            {
                                "type": "tool_result",
                                "content": "remote: https://github.com/owner/myapp/pull/new/feature-y",
                            }
                        ],
                    },
                }
            )
            + "\n"
        )

        # Create project-c (different repo)
        project_c = projects_dir / "-home-user-projects-other"
        project_c.mkdir(parents=True)

        session_c1 = project_c / "ghi789.jsonl"
        session_c1.write_text(
            json.dumps(
                {
                    "type": "user",
                    "timestamp": "2025-01-03T10:00:00.000Z",
                    "message": {"role": "user", "content": "Push to other repo"},
                }
            )
            + "\n"
            + json.dumps(
                {
                    "type": "assistant",
                    "timestamp": "2025-01-03T10:00:05.000Z",
                    "message": {
                        "role": "assistant",
                        "content": [
                            {
                                "type": "tool_result",
                                "content": "remote: https://github.com/someone/other/pull/new/main",
                            }
                        ],
                    },
                }
            )
            + "\n"
        )

        # Create project-d (no repo detected)
        project_d = projects_dir / "-home-user-projects-norepo"
        project_d.mkdir(parents=True)

        session_d1 = project_d / "jkl012.jsonl"
        session_d1.write_text(
            json.dumps(
                {
                    "type": "user",
                    "timestamp": "2025-01-04T10:00:00.000Z",
                    "message": {"role": "user", "content": "No git push here"},
                }
            )
            + "\n"
            + json.dumps(
                {
                    "type": "assistant",
                    "timestamp": "2025-01-04T10:00:05.000Z",
                    "message": {
                        "role": "assistant",
                        "content": [{"type": "text", "text": "Done!"}],
                    },
                }
            )
            + "\n"
        )

        yield projects_dir


class TestFindAllSessionsGroupBy:
    """Tests for find_all_sessions with group_by parameter."""

    def test_group_by_path_default(self, mock_projects_with_repos):
        """Test that group_by='path' (default) groups by folder."""
        result = find_all_sessions(mock_projects_with_repos)

        # Should have 4 projects (one per folder)
        assert len(result) == 4

        project_names = [p["name"] for p in result]
        # get_project_display_name transforms paths differently
        assert any("feature-x" in name for name in project_names)
        assert any("feature-y" in name for name in project_names)
        assert "other" in project_names
        assert "norepo" in project_names

    def test_group_by_repo_merges_same_repo(self, mock_projects_with_repos):
        """Test that group_by='repo' groups sessions from same repo together."""
        result = find_all_sessions(mock_projects_with_repos, group_by="repo")

        # Should have 3 projects: owner/myapp, someone/other, norepo (fallback)
        assert len(result) == 3

        project_names = [p["name"] for p in result]
        assert "owner/myapp" in project_names
        assert "someone/other" in project_names
        # The no-repo project should fallback to path-based name
        assert "norepo" in project_names

    def test_group_by_repo_includes_is_repo_flag(self, mock_projects_with_repos):
        """Test that projects have is_repo flag set correctly."""
        result = find_all_sessions(mock_projects_with_repos, group_by="repo")

        for project in result:
            if project["name"] in ["owner/myapp", "someone/other"]:
                assert project.get("is_repo") is True
            else:
                assert project.get("is_repo") is False

    def test_group_by_repo_sessions_have_cwd(self, mock_projects_with_repos):
        """Test that sessions include cwd (original path) when grouping by repo."""
        result = find_all_sessions(mock_projects_with_repos, group_by="repo")

        # Find the myapp project
        myapp = next(p for p in result if p["name"] == "owner/myapp")

        # Should have 2 sessions from different worktrees
        assert len(myapp["sessions"]) == 2

        # Each session should have a cwd showing original path
        cwds = [s.get("cwd") for s in myapp["sessions"]]
        assert any("feature-x" in cwd for cwd in cwds)
        assert any("feature-y" in cwd for cwd in cwds)

    def test_group_by_repo_fallback_to_path(self, mock_projects_with_repos):
        """Test that sessions without repo fall back to path grouping."""
        result = find_all_sessions(mock_projects_with_repos, group_by="repo")

        # The norepo project should exist with path-based grouping
        norepo = next(p for p in result if p["name"] == "norepo")
        assert norepo is not None
        assert norepo.get("is_repo") is False
        assert len(norepo["sessions"]) == 1


class TestAllGroupByCommand:
    """Tests for the --group-by CLI option."""

    def test_group_by_option_exists(self):
        """Test that --group-by option is available."""
        runner = CliRunner()
        result = runner.invoke(cli, ["all", "--help"])

        assert result.exit_code == 0
        assert "--group-by" in result.output
        assert "path" in result.output
        assert "repo" in result.output

    def test_group_by_repo_in_dry_run(self, mock_projects_with_repos, output_dir):
        """Test that --group-by repo works in dry run mode."""
        runner = CliRunner()
        result = runner.invoke(
            cli,
            [
                "all",
                "--source",
                str(mock_projects_with_repos),
                "--output",
                str(output_dir),
                "--group-by",
                "repo",
                "--dry-run",
            ],
        )

        assert result.exit_code == 0
        # Should show repo-grouped projects
        assert "owner/myapp" in result.output
        assert "someone/other" in result.output

    def test_group_by_repo_creates_repo_directories(
        self, mock_projects_with_repos, output_dir
    ):
        """Test that --group-by repo creates flat directories with sanitized names."""
        runner = CliRunner()
        result = runner.invoke(
            cli,
            [
                "all",
                "--source",
                str(mock_projects_with_repos),
                "--output",
                str(output_dir),
                "--group-by",
                "repo",
            ],
        )

        assert result.exit_code == 0
        # Should create flat directories with owner-repo naming (not nested)
        assert (output_dir / "owner-myapp").exists()
        assert (output_dir / "someone-other").exists()
        # Should NOT create nested owner/repo directories
        assert not (output_dir / "owner" / "myapp").exists()


class TestDetectGithubRepo:
    """Tests for detect_github_repo function."""

    def test_detects_repo_from_git_push(self):
        """Test detecting repo from git push output."""
        loglines = [
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {
                            "type": "tool_result",
                            "content": "remote: https://github.com/dpatou/myproject/pull/new/feature",
                        }
                    ]
                },
            }
        ]
        assert detect_github_repo(loglines) == "dpatou/myproject"

    def test_skips_example_repo_names(self):
        """Test that example repo names like owner/repo are skipped."""
        loglines = [
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {
                            "type": "tool_result",
                            # Example in documentation followed by real repo
                            "content": (
                                "Use github.com/owner/repo/pull/new/branch for PRs. "
                                "Pushed to github.com/realowner/realrepo/pull/new/main"
                            ),
                        }
                    ]
                },
            }
        ]
        # Should skip "owner/repo" and return "realowner/realrepo"
        assert detect_github_repo(loglines) == "realowner/realrepo"

    def test_returns_none_if_only_example_repos(self):
        """Test that None is returned if only example repos are found."""
        loglines = [
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {
                            "type": "tool_result",
                            "content": "Example: github.com/owner/repo/pull/new/feature",
                        }
                    ]
                },
            }
        ]
        assert detect_github_repo(loglines) is None

    def test_returns_none_if_no_match(self):
        """Test that None is returned if no repo is found."""
        loglines = [
            {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": "No git push here"}]},
            }
        ]
        assert detect_github_repo(loglines) is None
