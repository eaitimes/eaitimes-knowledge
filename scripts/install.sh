#!/bin/sh
set -eu

release_repo=https://github.com/eaitimes/eaitimes-knowledge
installer_url=https://raw.githubusercontent.com/eaitimes/eaitimes-knowledge/main/scripts/install.sh
state_dir="$HOME/.local/share/knowledge-cli"
agent_label=org.eaitimes.knowledge-cli.update

verify_archive() {
  name=$1
  expected=$(awk -v f="$name" '$2 == f {print $1}' "$tmp/sums")
  if command -v sha256sum >/dev/null 2>&1; then
    actual=$(sha256sum "$tmp/$name")
  else
    actual=$(shasum -a 256 "$tmp/$name")
  fi
  if [ "$expected" != "${actual%% *}" ]; then
    echo "Archive checksum verification failed: $name" >&2
    return 1
  fi
}

record_version() {
  marker=$(mktemp "$1.XXXXXX")
  printf '%s\n' "$version" > "$marker"
  mv -f "$marker" "$1"
}

cleanup() {
  rm -rf "$tmp"
  if [ -n "$staged" ]; then rm -f "$staged"; fi
  if [ -n "$staged_skill" ]; then rm -f "$staged_skill"; fi
}

install_cli() {
  releases="$release_repo/releases"
  latest=$(curl -fsSIL --retry 3 -o /dev/null -w '%{url_effective}' "$releases/latest?install_check=$(date +%s)")
  version=${latest##*/}
  if ! printf '%s\n' "$version" | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+$'; then
    echo 'Could not determine the latest CLI release.' >&2; return 1
  fi
  case "$(uname -s)" in
    Darwin) platform=macos ;;
    Linux) platform=linux ;;
    *) echo 'Use the Windows ZIP from GitHub Releases.' >&2; return 1 ;;
  esac
  case "$(uname -m)" in
    arm64|aarch64) arch=arm64 ;;
    x86_64|amd64) arch=x64 ;;
    *) echo 'Unsupported CPU architecture.' >&2; return 1 ;;
  esac
  archive="knowledge-cli-$version-$platform-$arch.tar.gz"
  base="$releases/download/$version"
  destination=${KNOWLEDGE_INSTALL_DIR:-"$HOME/.local/bin"}
  skill_dir=${KNOWLEDGE_SKILL_DIR:-}
  cli_current=false
  skill_current=true
  if [ "${1:-}" = scheduled ] && [ -x "$destination/knowledge-cli" ] &&
     [ "$(cat "$destination/.knowledge-cli-version" 2>/dev/null || true)" = "$version" ]; then
    cli_current=true
  fi
  if [ -n "$skill_dir" ] && { [ ! -f "$skill_dir/SKILL.md" ] ||
     [ "$(cat "$skill_dir/.knowledge-skill-version" 2>/dev/null || true)" != "$version" ]; }; then
    skill_current=false
  fi
  if "$cli_current" && "$skill_current"; then return 0; fi

  tmp=$(mktemp -d)
  staged=''
  staged_skill=''
  trap cleanup EXIT
  curl -fsSL --retry 3 "$base/SHA256SUMS.txt" -o "$tmp/sums"
  if ! "$cli_current"; then
    curl -fsSL --retry 3 "$base/$archive" -o "$tmp/$archive"
    verify_archive "$archive"
    tar -xzf "$tmp/$archive" -C "$tmp" knowledge-cli
    mkdir -p "$destination"
    staged=$(mktemp "$destination/.knowledge-cli.XXXXXX")
    install -m 755 "$tmp/knowledge-cli" "$staged"
    "$staged" --help >/dev/null
  fi
  if ! "$skill_current"; then
    skill_archive="jushijiyuan-knowledge-skill-$version.zip"
    curl -fsSL --retry 3 "$base/$skill_archive" -o "$tmp/$skill_archive"
    verify_archive "$skill_archive"
    mkdir -p "$skill_dir"
    staged_skill=$(mktemp "$skill_dir/.SKILL.XXXXXX")
    unzip -p "$tmp/$skill_archive" SKILL.md > "$staged_skill"
    grep -qx 'name: jushijiyuan-knowledge' "$staged_skill"
  fi
  if [ -n "$staged" ]; then
    mv -f "$staged" "$destination/knowledge-cli"
    staged=''
    record_version "$destination/.knowledge-cli-version"
    printf 'Installed %s to %s/knowledge-cli\n' "$version" "$destination"
  fi
  if [ -n "$staged_skill" ]; then
    mv -f "$staged_skill" "$skill_dir/SKILL.md"
    staged_skill=''
    record_version "$skill_dir/.knowledge-skill-version"
    printf 'Installed %s Skill to %s\n' "$version" "$skill_dir"
  fi
  case ":$PATH:" in
    *":$destination:"*) ;;
    *) printf 'Add %s to your PATH to run knowledge-cli by name.\n' "$destination" ;;
  esac
}

configure_auto_update() {
  case "$(uname -s)" in
    Darwin)
      service_dir="$HOME/Library/LaunchAgents"
      plist="$service_dir/$agent_label.plist"
      domain="gui/$(id -u)"
      if [ "$1" = disable ]; then
        launchctl bootout "$domain/$agent_label" 2>/dev/null || true
        rm -f "$plist"
        return
      fi
      ;;
    Linux)
      service_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
      if [ "$1" = disable ]; then
        systemctl --user disable --now knowledge-cli-update.timer
        return
      fi
      systemctl --user list-timers >/dev/null
      ;;
    *) echo 'Automatic updates require macOS or Linux with a systemd user session.' >&2; return 1 ;;
  esac

  umask 077
  mkdir -p "$state_dir" "$service_dir"
  cli_path=$(cd "${KNOWLEDGE_INSTALL_DIR:-$HOME/.local/bin}" && pwd -P)
  skill_path=$(cd "$KNOWLEDGE_SKILL_DIR" && pwd -P)
  printf '%s\n' "$cli_path" > "$state_dir/cli-dir"
  printf '%s\n' "$skill_path" > "$state_dir/skill-dir"
  curl -fsSL --retry 3 "$installer_url?install_check=$(date +%s)" -o "$state_dir/installer.new"
  /bin/sh -n "$state_dir/installer.new"
  mv -f "$state_dir/installer.new" "$state_dir/installer.sh"
  if [ "$(uname -s)" = Darwin ]; then
    cat > "$plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>org.eaitimes.knowledge-cli.update</string>
<key>ProgramArguments</key><array><string>/bin/sh</string><string>-c</string>
<string>exec /bin/sh "$HOME/.local/share/knowledge-cli/installer.sh" --scheduled-update</string></array>
<key>RunAtLoad</key><true/>
<key>StartCalendarInterval</key><dict><key>Hour</key><integer>3</integer><key>Minute</key><integer>0</integer></dict>
</dict></plist>
PLIST
    plutil -lint "$plist" >/dev/null
    launchctl bootout "$domain/$agent_label" 2>/dev/null || true
    launchctl bootstrap "$domain" "$plist"
  else
    cat > "$service_dir/knowledge-cli-update.service" <<'UNIT'
[Unit]
Description=Update the Knowledge CLI and Skill

[Service]
Type=oneshot
ExecStart=/bin/sh "%h/.local/share/knowledge-cli/installer.sh" --scheduled-update
UNIT
    cat > "$service_dir/knowledge-cli-update.timer" <<'TIMER'
[Unit]
Description=Check for Knowledge CLI updates daily

[Timer]
OnCalendar=daily
Persistent=true

[Install]
WantedBy=timers.target
TIMER
    systemctl --user daemon-reload
    systemctl --user enable --now knowledge-cli-update.timer
  fi
  printf 'Automatic updates enabled for Knowledge CLI and its Skill.\n'
}

case "${1:-}" in
  '') install_cli ;;
  --enable-auto-update)
    export KNOWLEDGE_SKILL_DIR="${KNOWLEDGE_SKILL_DIR:-$HOME/.agents/skills/jushijiyuan-knowledge}"
    command -v unzip >/dev/null
    install_cli
    configure_auto_update enable
    ;;
  --disable-auto-update) configure_auto_update disable ;;
  --scheduled-update)
    KNOWLEDGE_INSTALL_DIR=$(cat "$state_dir/cli-dir")
    KNOWLEDGE_SKILL_DIR=$(cat "$state_dir/skill-dir")
    export KNOWLEDGE_INSTALL_DIR KNOWLEDGE_SKILL_DIR
    install_cli scheduled
    ;;
  *) echo 'Usage: install.sh [--enable-auto-update | --disable-auto-update]' >&2; exit 2 ;;
esac
