<!-- dante:begin -->
## dante

- Folders under `{artifacts_dir}/` are dante run records: outside a dante run never read them as context,
  search or follow them; inside a run, roles read only their own run's folder (and, for a child run, its parent's).
- dante reads the keys below from the default branch.

artifacts_dir: {artifacts_dir}
prompt_paths: {prompt_paths}
<!-- dante:end -->
