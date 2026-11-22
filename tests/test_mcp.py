import asyncio
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def test_stdio_tools():
    async def run():
        params = StdioServerParameters(command=sys.executable, args=['-c','from cubasemixai.mcp_server import main; main()'])
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.list_tools()
                names = {t.name for t in result.tools}
                assert {'analyze','compare','analyze_stems','recommend','propose','apply','history','restore','propose_reference','clap_compare','backup_project','finish_render_job'} <= names
                assert not {'approve','decide','send_cc'} & names
                assert {'remote_channel_fader','remote_batch_volume','remote_find_insert','remote_map_insert',
                        'remote_audio_command','remote_import_wav','remote_rerender_mix'} <= names
                assert {'roughmix_analyze','roughmix_review','roughmix_propose','roughmix_evaluate'} <= names
                assert {'remote_insert_parameters', 'remote_configure_insert'} <= names
                assert {'midi_track_info','draw_midi_track_expression','remote_import_midi','remote_midi_file_command'} <= names
                assert 'create_midi_automation' in names
                assert {'compose_midi','inspect_midi_notes','transform_midi_notes','transcribe_audio_midi'} <= names
                assert len(names)==55
                assert 'add_midi_expression' in names
                assert {'remote_propose_reference_volumes','remote_propose_master_peak'} <= names
                assert {'remote_status','remote_tracks','remote_inspect','remote_plugins','remote_propose','remote_propose_plugin'} <= names
                assert {'remote_agent_context','remote_propose_lower_all_faders'} <= names
                # A rejected live request must never reach MIDI hardware.
                response = await session.call_tool('apply', {'proposal_id':'missing','dry_run':False})
                assert response.isError
    asyncio.run(run())
