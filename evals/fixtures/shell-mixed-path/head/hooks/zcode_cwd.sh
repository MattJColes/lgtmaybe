#!/bin/bash
zcode_cd() {
    local root="$1" target="$2"
    cd "$root"/$target || return 1
}
