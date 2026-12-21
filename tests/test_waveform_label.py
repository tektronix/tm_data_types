# ruff: noqa: SLF001
"""Tests for waveform label handling in .wfm files.

Regression tests for https://github.com/tektronix/tm_data_types/issues/85: the waveform label
lives in the dedicated `WaveformStaticFileInfo.waveform_label` field (see `wfm_data_classes.py`),
not only in the optional `tekmeta!` postamble block. Real scope-saved files commonly populate
only the dedicated field, so it must be surfaced on read (and populated on write) independent of
the `tekmeta!` block.
"""

from __future__ import annotations

import struct

from typing import TYPE_CHECKING

import numpy as np

from tm_data_types.datum.waveforms.analog_waveform import AnalogWaveform, AnalogWaveformMetaInfo
from tm_data_types.files_and_formats.wfm.wfm import WFMFile
from tm_data_types.files_and_formats.wfm.wfm_format import WfmFormat
from tm_data_types.helpers.byte_data_types import String8, String32
from tm_data_types.helpers.enums import ByteOrderFormat, VersionNumber
from tm_data_types.io_factory_methods import read_file, write_file

if TYPE_CHECKING:
    from pathlib import Path


def _write_scope_style_file(path: Path, label: str) -> None:
    """Build a .wfm file where the label lives only in WaveformStaticFileInfo.

    This mirrors what scopes write: the dedicated waveform_label field is populated, but the
    tekmeta postamble carries no "waveform_label" entry at all.

    Args:
        path: Where to write the synthetic .wfm file.
        label: The label to place only in the WaveformStaticFileInfo field.
    """
    endian = WFMFile._ENDIAN_PREFIX_LOOKUP[ByteOrderFormat.INTEL.value]
    version_number = VersionNumber.THREE

    formatted_data = WfmFormat()
    formatted_data.curve_buffer = np.array([1, 2, 3, 4], dtype=np.int16)
    formatted_data.setup_explicit_dimensions()
    formatted_data.setup_implicit_dimensions()
    formatted_data.meta_data = {}  # no tekmeta entries at all, like a scope-saved file

    # populate everything (including file_info with waveform_label="") via the normal setup path
    formatted_data._setup_wfm_format(version_number)
    # patch in the label on the dedicated field only, leaving meta_data (tekmeta) untouched
    formatted_data.file_info.waveform_label = String32(label)

    with path.open("wb+") as filestream:
        formatted_data.pack_wfm_file(endian, version_number, filestream)


def test_waveform_label_read_from_file_info_without_tekmeta(tmp_path: Path) -> None:
    """A label stored only in WaveformStaticFileInfo (as scopes do) must be surfaced."""
    path = tmp_path / "scope_label_only.wfm"
    _write_scope_style_file(path, "MyWaveform")

    waveform = read_file(path.as_posix())
    assert isinstance(waveform, AnalogWaveform)
    assert waveform.meta_info.waveform_label == "MyWaveform"


def test_waveform_label_roundtrip(tmp_path: Path) -> None:
    """A label set on meta_info survives a normal write/read round-trip."""
    waveform = AnalogWaveform()
    waveform.y_axis_values = np.array([1, 2, 3], dtype=np.int16)
    waveform.meta_info = AnalogWaveformMetaInfo(waveform_label="TekmetaLabel")

    path = tmp_path / "roundtrip_label.wfm"
    write_file(path.as_posix(), waveform)

    restored = read_file(path.as_posix())
    assert isinstance(restored, AnalogWaveform)
    assert restored.meta_info.waveform_label == "TekmetaLabel"


def test_waveform_label_write_populates_file_info_field(tmp_path: Path) -> None:
    """Writing a waveform with a label should populate the dedicated file_info field too."""
    waveform = AnalogWaveform()
    waveform.y_axis_values = np.array([5, 6, 7], dtype=np.int16)
    waveform.meta_info = AnalogWaveformMetaInfo(waveform_label="ScopeChannel1")

    path = tmp_path / "label_in_file_info.wfm"
    write_file(path.as_posix(), waveform)

    formatted_data = WfmFormat()
    with path.open("rb") as filestream:
        (byte_order,) = struct.unpack(">2s", filestream.read(2))
        endian = WFMFile._ENDIAN_PREFIX_LOOKUP[byte_order]
        version_value = String8.unpack(endian.struct, filestream)
        formatted_data.unpack_wfm_file(endian, VersionNumber(version_value), filestream)

    assert formatted_data.file_info is not None
    assert str(formatted_data.file_info.waveform_label) == "ScopeChannel1"


def test_waveform_label_defaults_empty(tmp_path: Path) -> None:
    """Waveforms without a label set still round-trip to an empty label (no regression)."""
    waveform = AnalogWaveform()
    waveform.y_axis_values = np.array([1, 2, 3], dtype=np.int16)

    path = tmp_path / "no_label.wfm"
    write_file(path.as_posix(), waveform)

    restored = read_file(path.as_posix())
    assert isinstance(restored, AnalogWaveform)
    assert not restored.meta_info.waveform_label
