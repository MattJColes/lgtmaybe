#!/bin/bash
zcode_cd() {
    local target="$1"
    cd "$target" || return 1
}
