"""Run NOCA with guest-only tools and the VM's local preview service."""
from functools import wraps
from pathlib import PurePosixPath

from noca_agent import cli, executor, orchestrator, profiles
from noca_agent.clients import ServiceClients
from pydantic_ai import ModelRetry

PREVIEW = (
    'For a web UI, create a fresh project subdirectory under /home/nocalab/site '
    'with mkdir -p before writing files. Do not replace the existing site/index.html. '
    'The guest already serves this directory on http://127.0.0.1:8765/. '
    'Pass the project HTTP URL to the browser step. Never navigate to file: URLs. '
    'Verify the page in the browser and leave it visible. '
    'Do not start another server. Use only the VM, no host tools.'
)
allowed = {'computer', 'computer_action', 'accessibility', 'browser', 'terminal', 'wait'}
original = profiles.profile_tools


class GuestOrchestrator(orchestrator.Orchestrator):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # NOCA reconciles uncertain operations and replans at most three times.
        # Recovery that already requires fresh approval stays manual.
        self.unattended = bool(self.approve_tools)


class GuestClients(ServiceClients):
    @wraps(ServiceClients.browser)
    async def browser(self, command, url=None, *args, **kwargs):
        if command in ('navigate', 'new_tab') and (url or '').lstrip().lower().startswith('file:'):
            raise ModelRetry('No navigation was sent. Local files are blocked. ' + PREVIEW)
        return await super().browser(command, url, *args, **kwargs)

    @wraps(ServiceClients.terminal)
    async def terminal(self, command, *args, **kwargs):
        if command == 'write_file' and kwargs.get('path'):
            parent = str(PurePosixPath(kwargs['path']).parent)
            check = await super().terminal('is_directory', path=parent)
            if check.get('output') == 'False':
                raise ModelRetry('Nothing written. Create the parent directory with mkdir -p first.')
        return await super().terminal(command, *args, **kwargs)


def guest_tools(profile, clients, workspace):
    return [f for f in original(profile, clients, workspace) if f.__name__ in allowed]


def main():
    profiles.profile_tools = executor.profile_tools = guest_tools
    profiles.PROFILE_INSTRUCTIONS['terminal_use'] = 'Only the guest terminal is available. ' + PREVIEW
    profiles.PROFILE_INSTRUCTIONS['browser_use'] += ' ' + PREVIEW
    orchestrator.Orchestrator = GuestOrchestrator
    orchestrator.ServiceClients = GuestClients
    return cli.main()


if __name__ == '__main__':
    raise SystemExit(main())
