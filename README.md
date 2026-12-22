# Ascend Info

[Open Ascend Info](https://huawei-csl.github.io/ascend-info/) to browse and compare device profiles in your browser.

On GitHub, open [index.html](index.html) and click **Download raw file**. Open the downloaded file in a browser. It works offline as a single file.

Search or filter the catalog and click a column to sort. Select a device by name or checkbox to see its properties immediately. Select more devices to compare them side by side.

Copy the address from your browser to share the current selection, searches, sort order, and property filters.

Check any combination of **Platform**, **Compute**, **Memory**, **Instructions**, and **Others**. All five start checked. Others shows every source field without a dedicated summary row under its original INI section, including keys and sections introduced in future CANN releases.

## Refresh the data

Run `./build.py` with Python 3.11+, `curl`, and `dpkg-deb`. The script downloads the CANN Linux aarch64 toolkit from Huawei into a temporary directory under `/tmp`. It reads the nested installer archives without executing them and removes the temporary download on exit. The toolkit download is about 1.58 GB. Use `./build.py --version VERSION` for another release with the same packaging layout.

The build writes `index.html` and a merged JSON file named `platform-config_DATE_cann-VERSION_linux-aarch64.json`. The JSON records the package URL and SHA-256, extraction time, and build host OS and architecture. It preserves the INI sections and field values as strings, including empty values. The overview converts byte sizes to binary units and leaves the memory bandwidth values in the units used by the configuration.

**Compute** shows the Cube dimensions from `AICoreSpec.cube_m_size`, `cube_k_size` and `cube_n_size`, and the separate `DtypeMKN` tile entries in M × K × N order. The vector register length is shown in bytes. Predicate and wide register widths are shown as recorded. AI Core and Vector Core `vec_calc_size` have separate rows because their values can differ.

**Platform** shows architecture IDs and CCEC compiler targets. **Memory** includes the L0A zN layout flag.

**Instructions** groups intrinsics by name within each core map and compares their listed type codes as sets. The counts measure distinct names per map, and names can appear in more than one map. **Others** includes the original indexed entries.
