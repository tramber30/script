#!/usr/bin/env bash
# Wrapper Steam : lance Path of Building + Awakened PoE Trade avec le jeu

APPIMAGE="$HOME/Applications/Awakened-PoE-Trade-3.30.102.AppImage"
POB_ID="community.pathofbuilding.PathOfBuilding"            # vérifier avec: flatpak list
APT_UNIT="poe-apt"

started_apt=0
started_pob=0

DEBUG_LOG="/tmp/poe2-launch.log"

echo "" > $DEBUG_LOG
debug() { echo "$@" >> $DEBUG_LOG; }

# Environnement propre : Steam pollue LD_LIBRARY_PATH / LD_PRELOAD, ce qui
# peut casser flatpak et les AppImage lancés depuis un wrapper
clean() { env -u LD_PRELOAD -u LD_LIBRARY_PATH "$@"; }

debug "start Awak"

# Awakened PoE Trade (évite le double lancement)
if ! pgrep -fi "Awakened-PoE-Trade" >> $DEBUG_LOG; then
#    clean setsid "$APPIMAGE" >/dev/null 2>&1 &
#    clean setsid "$APPIMAGE" >> $DEBUG_LOG 2>&1 &
    clean systemd-run --user --scope --quiet --collect --unit="$APT_UNIT" "$APPIMAGE" >> $DEBUG_LOG 2>&1 &
    started_apt=1
fi

debug "start PoB"

# Path of Building
if ! flatpak ps --columns=application | grep -qx "$POB_ID"; then
#    clean flatpak run "$POB_ID" >/dev/null 2>&1 &
    clean flatpak run "$POB_ID" poe2 >> $DEBUG_LOG 2>&1 &
    started_pob=1
fi

cleanup() {
    debug "in cleanup"
#    (( started_apt )) && pkill -f "Awakened-PoE-Trade"
    (( started_apt )) && systemctl --user stop $APT_UNIT.scope 2>> $DEBUG_LOG
    debug "now pob"
    (( started_pob )) && flatpak kill "$POB_ID" 2>> $DEBUG_LOG
}
trap cleanup EXIT


debug "launch game ${@} "
# Lance le jeu (pas de exec, sinon le trap ne s'exécute jamais)
"$@"

