# keyboard autorepeat settings
# xset r rate <delay> <rate>
if [ -n "$DISPLAY" ] && command -v xset >/dev/null 2>&1; then
    xset r rate 220 50
fi
