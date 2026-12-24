from mcp.server.fastmcp import FastMCP
from .ace import (ace_status, ace_generate, ace_separate_stems, ace_transcribe,
                  ace_export, ace_reference_analysis, ace_roughmix, ace_import_cubase)
from .analysis import analyze, compare, analyze_stems
from .proposals import recommend
from .engine import integrate, propose_reference
from .evaluation import evaluate_render, compare_sections, export_ab, export_report
from .listening import clap_compare
from .backup import backup_project, verify_backup, restore_project
from .calibration import calibration_report
from .mastering import master_chain
from .render import create_render_job, finish_render_job
from .workflow import Workflow
from .remote.tools import (remote_status, remote_tracks, remote_channel_fader, remote_inspect, remote_plugins,
                          remote_propose, remote_propose_plugin, remote_propose_reference_volumes,
                          remote_propose_lower_all_faders, remote_propose_master_peak)
from .remote.audio_import import remote_import_wav, remote_rerender_mix, remote_import_midi, remote_midi_file_command
from .remote.operations import remote_batch_volume, remote_find_insert, remote_map_insert, remote_audio_command
from .remote.insert_chain import remote_insert_parameters, remote_configure_insert
from .remote.agent import remote_agent_context
from .midi_automation import create_midi_automation
from .midi_composer import compose_midi, inspect_midi_notes, transform_midi_notes, transcribe_audio_midi
from .midi_expression import add_midi_expression
from .midi_track import midi_track_info, draw_midi_track_expression

from .roughmix import roughmix_analyze, roughmix_review, roughmix_propose, roughmix_evaluate

server = FastMCP('CubaseMixAI')
for function in (ace_status, ace_generate, ace_separate_stems, ace_transcribe,
                 ace_export, ace_reference_analysis, ace_roughmix, ace_import_cubase,
                 compose_midi, inspect_midi_notes, transform_midi_notes, transcribe_audio_midi, create_midi_automation, midi_track_info, draw_midi_track_expression, remote_import_midi, remote_midi_file_command, remote_insert_parameters, remote_configure_insert, roughmix_analyze, roughmix_review, roughmix_propose, roughmix_evaluate, analyze,compare,analyze_stems,recommend,integrate,propose_reference,evaluate_render,
                 compare_sections,export_ab,export_report,clap_compare,backup_project,verify_backup,
                 restore_project,calibration_report,master_chain,create_render_job,finish_render_job,
                 remote_rerender_mix,remote_import_wav,remote_batch_volume,remote_find_insert,remote_map_insert,
                 remote_audio_command,remote_status,remote_tracks,remote_channel_fader,remote_inspect,remote_plugins,
                 remote_agent_context,remote_propose,remote_propose_plugin,remote_propose_reference_volumes,remote_propose_lower_all_faders,
                 remote_propose_master_peak,add_midi_expression):
    server.tool()(function)

@server.tool()
def propose(mapping_path: str, changes: list[dict], reason: str) -> dict:
    """Create a pending proposal. Approval requires the separate local review UI."""
    return Workflow().create(mapping_path,changes,reason)

@server.tool()
def apply(proposal_id: str, dry_run: bool = True) -> dict:
    """Preview or send a locally approved, unexpired, single-use proposal."""
    return Workflow().apply(proposal_id,dry_run=dry_run)

@server.tool()
def history() -> list[dict]:
    return Workflow().history()

@server.tool()
def restore(proposal_id: str) -> dict:
    """Create a reverse proposal requiring fresh local approval; no immediate MIDI."""
    return Workflow().restore_proposal(proposal_id)


def main():
    server.run(transport='stdio')
