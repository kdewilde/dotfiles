SDKMAN_INIT="$HOME/.sdkman/bin/sdkman-init.sh"

if [[ -r "$SDKMAN_INIT" ]]; then
source "$SDKMAN_INIT"
fi

unset SDKMAN_INIT
