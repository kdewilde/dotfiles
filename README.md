# dotfiles

Your dotfiles are how you personalize your system. These are mine.

I was a little tired of having long alias files and everything strewn about
(which is extremely common on other dotfiles projects, too). That led to this
project being much more topic-centric. I realized I could split a lot of things
up into the main areas I used (vim, git, system libraries, and so on), so I
structured the project accordingly.


## topical

Everything's built around topic areas. If you're adding a new area to your
forked dotfiles — say, "Java" — you can simply add a `java` directory and put
files in there. Anything with an extension of `.zsh` will get automatically
included into your shell. Anything with an extension of `.symlink` will get
symlinked without extension into `$HOME` when you run `script/symlink`.

## components

There's a few special files in the hierarchy.

- **bin/**: Anything in `bin/` will get added to your `$PATH` and be made
  available everywhere.
- **topic/\*.zsh**: Any files ending in `.zsh` get loaded into your
  environment. A file named `*<env>.zsh` (env: `home` or `work`) loads
  only on that environment; unsuffixed `.zsh` files always load.
- **topic/path.zsh**: Any file named `path.zsh` is loaded first and is
  expected to setup `$PATH` or similar.
- **topic/completion.zsh**: Any file named `completion.zsh` is loaded
  last and is expected to setup autocomplete.
- **topic/install.sh**: Any file named `install.sh` is executed when you run `script/install`. To avoid being loaded automatically, its extension is `.sh`, not `.zsh`.
- **topic/\*.symlink**: Any file ending in `*.symlink` gets symlinked into
  your `$HOME`. This is so you can keep all of those versioned in your dotfiles
  but still keep those autoloaded files in your home directory. These get
  symlinked in when you run `script/bootstrap`. A file *or directory* named
  `*<env>.symlink` (env: `home` or `work`) is linked only on that
  environment; unsuffixed `*.symlink` entries are shared, and an
  env-specific variant wins over the shared one for the same target.
  `*.symlink` directories are linked as a whole. The environment is
  chosen per device: `script/symlink --env <home|work>` (or
  `$DOTFILES_ENV` for that run), remembered in the gitignored
  `.environment` state file — delete it to be asked again. Shell startup
  reads the same choice (env var, else `.environment`) and loads no
  suffixed `.zsh` files when neither is set.

## install

Run this:

```sh
git clone https://github.com/kdewilde/dotfiles.git ~/dotfiles
cd ~/dotfiles
script/symlink
```

This will symlink the appropriate files in `dotfiles` to your home directory,
then run `script/install`, which runs every topic's `install.sh` (e.g.
`vim/install.sh` ensures vim has `+clipboard`). Run `script/install` on its
own any time to re-run just the topic installers. On a terminal it first
shows a keyboard toggle TUI (Up/Down or `j`/`k`, SPACE toggles, ENTER on
`START` runs — everything on by default; `q`/`Esc` aborts); your choices are remembered
per-device in `.install-state` (gitignored — delete it to reset), and
installers not yet in that file default to off marked `(new)` until you
enable them once. `script/install --list` prints the list without installing
anything, and `--yes` skips the menu. An installer describes itself to
`script/install` with header comments (`# install-description: ...`,
optional `# install-requires: brew` and `# install-default: off`).
Everything is configured and tweaked within `~/dotfiles`.

The main file you'll want to change right off the bat is `zsh/zshrc.symlink`,
which sets up a few paths that'll be different on your particular machine.
