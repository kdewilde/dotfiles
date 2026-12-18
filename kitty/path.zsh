if [ -d "$HOME/.local/kitty.app" ]; then
    export KITTY_HOME="$HOME/.local/kitty.app"
    export PATH="$KITTY_HOME/bin:$PATH"
fi
