#!/bin/zsh
# Backward-compatible wrapper: run the whole pipeline on one or more targets.
# Equivalent to: jwstcomp run <target> ...   (see README.md)
exec jwstcomp run "$@"
