#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scripts/soffice-doc-to-pdf.sh <input.doc|docx|ppt|pptx|wps|odt|rtf> [output_dir]

Examples:
  scripts/soffice-doc-to-pdf.sh ./data/example.docx
  scripts/soffice-doc-to-pdf.sh ./data/example.docx ./output

Environment:
  DOCUMENT_CONVERT_TIMEOUT_SECONDS  Convert timeout in seconds, default: 180
EOF
}

if [[ $# -lt 1 || $# -gt 2 ]]; then
  usage
  exit 2
fi

input_file="$1"
output_dir="${2:-$(pwd)}"
timeout_seconds="${DOCUMENT_CONVERT_TIMEOUT_SECONDS:-180}"

if [[ ! -f "$input_file" ]]; then
  echo "Input file does not exist: $input_file" >&2
  exit 1
fi

soffice_bin="$(command -v soffice || command -v libreoffice || true)"
if [[ -z "$soffice_bin" ]]; then
  echo "LibreOffice is not installed or soffice/libreoffice is not in PATH" >&2
  exit 1
fi

mkdir -p "$output_dir"

work_dir="$(mktemp -d "${TMPDIR:-/tmp}/openqa_soffice_convert_XXXXXX")"
cleanup() {
  rm -rf "$work_dir"
}
trap cleanup EXIT

input_ext="${input_file##*.}"
input_ext_lower="$(printf '%s' "$input_ext" | tr '[:upper:]' '[:lower:]')"
safe_input="$work_dir/source.${input_ext_lower}"
profile_dir="$work_dir/lo-profile"
mkdir -p "$profile_dir"
cp "$input_file" "$safe_input"

export HOME="$work_dir"
export LANG="${LANG:-C.UTF-8}"
export LC_ALL="${LC_ALL:-C.UTF-8}"
export SAL_USE_VCLPLUGIN=svp

if command -v timeout >/dev/null 2>&1; then
  timeout "$timeout_seconds" "$soffice_bin" \
    --headless \
    --nologo \
    --nofirststartwizard \
    --norestore \
    --nodefault \
    --invisible \
    --nolockcheck \
    "-env:UserInstallation=file://$profile_dir" \
    --convert-to pdf \
    --outdir "$work_dir" \
    "$safe_input"
else
  "$soffice_bin" \
    --headless \
    --nologo \
    --nofirststartwizard \
    --norestore \
    --nodefault \
    --invisible \
    --nolockcheck \
    "-env:UserInstallation=file://$profile_dir" \
    --convert-to pdf \
    --outdir "$work_dir" \
    "$safe_input"
fi

converted_pdf="$work_dir/source.pdf"
if [[ ! -f "$converted_pdf" ]]; then
  echo "PDF conversion failed: source.pdf was not generated" >&2
  exit 1
fi

base_name="$(basename "$input_file")"
target_pdf="$output_dir/${base_name%.*}.pdf"
cp "$converted_pdf" "$target_pdf"

echo "$target_pdf"
