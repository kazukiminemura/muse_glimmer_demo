"""Expose only guest tools in the web-enabled VM profile."""
from noca_agent import profiles

original = profiles.profile_tools
allowed = {'computer', 'computer_action', 'accessibility', 'browser', 'terminal', 'wait'}


def guest_tools(profile, clients, workspace):
    return [f for f in original(profile, clients, workspace) if f.__name__ in allowed]


profiles.profile_tools = guest_tools
profiles.PROFILE_INSTRUCTIONS['terminal_use'] = (
    'Only the guest terminal is available. Do not use host files or host commands.')
from noca_agent import executor, cli

executor.profile_tools = guest_tools
raise SystemExit(cli.main())
