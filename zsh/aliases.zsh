alias reload!='. ~/.zshrc'

alias cls='clear' # Good 'ol Clear Screen command

alias open="xdg-open"
alias ll="ls -lhA"

alias r="ranger"

alias o="opencode"
# alias c="claude"

alias vimrc="vim ~/.vimrc"
alias zshrc="vim ~/.zshrc"
alias i3conf="vim ~/.config/i3/config"
alias rcconf="vim ~/.config/ranger/rc.conf"

alias scdlmix="scdl -l https://soundcloud.com/ikno/sets/checkout-mixes --download-archive ~/memo/soundcloud/archive.txt -c --path ~/share/music"

# alias postman="~/myapps/Postman/app/Postman &|"
# alias robo3t="~/myapps/robo3t/bin/robo3t &|"


# TODO CHECK THESE FOR ZSH GIT MAPPING CONFLICTS
alias gP="cd $PROJECTS_HOME"
alias gpp="cd $PROJECTS_HOME"

alias g.="cd $DOT_HOME"
alias gm="cd $MEMO_HOME"
alias gs="cd $SHARE_HOME"
alias gk="cd $QMK_HOME"
alias gq="cd $QMK_HOME"
alias gd="cd ~/Downloads"
# alias gh="cd ~"

# git commands
alias gaa='git add --all'
alias gst='git status'
alias gcmsg="source $DOT_HOME/bin/jira-committer"
alias gc='git commit --verbose'
alias gc!='git commit --verbose --amend'
alias gp='git push'
alias gf='git fetch'

# lazygit
alias g='lazygit'
alias lazy='lazygit'
alias lg='lazygit'

# npm alias
alias npmi='npm i'
