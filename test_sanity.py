# /// script
# dependencies = [
#   "pytest-lsp",
# ]
# ///

import asyncio

import pytest
import pytest_lsp
from lsprotocol.types import (
    TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS,
    ClientCapabilities,
    CodeAction,
    CodeActionContext,
    CodeActionParams,
    DidChangeTextDocumentParams,
    DidCloseTextDocumentParams,
    DidOpenTextDocumentParams,
    DidSaveTextDocumentParams,
    InitializeParams,
    TextDocumentContentChangeWholeDocument,
    TextDocumentIdentifier,
    TextDocumentItem,
    VersionedTextDocumentIdentifier,
)
from pytest_lsp import ClientServerConfig, LanguageClient


@pytest_lsp.fixture(
    config=ClientServerConfig(
        server_command=["./shellcheck-langserver"],
    ),
)
async def client(lsp_client: LanguageClient):
    params = InitializeParams(capabilities=ClientCapabilities())
    await lsp_client.initialize_session(params)
    yield
    await lsp_client.shutdown_session()


@pytest.mark.asyncio
async def test_lint_missing_shebang(client: LanguageClient):
    uri = "file:///tmp/test.sh"
    client.text_document_did_open(
        DidOpenTextDocumentParams(
            text_document=TextDocumentItem(
                uri=uri,
                language_id="sh",
                version=0,
                text="",
            )
        )
    )
    await client.wait_for_notification(TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    assert uri in client.diagnostics
    assert len(client.diagnostics[uri]) == 1
    assert client.diagnostics[uri][0].code == "SC2148"


@pytest.mark.asyncio
async def test_lint_unquoted_variable(client: LanguageClient):
    uri = "file:///tmp/test.sh"
    client.text_document_did_open(
        DidOpenTextDocumentParams(
            text_document=TextDocumentItem(
                uri=uri,
                language_id="sh",
                version=0,
                text="#!/bin/sh\n\n\t\techo $1\n",
            )
        )
    )
    await client.wait_for_notification(TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    diagnostic = client.diagnostics[uri][0]
    assert diagnostic.code == "SC2086"
    assert diagnostic.range.start.line == 2
    assert diagnostic.range.start.character == 7
    assert diagnostic.range.end.line == 2
    assert diagnostic.range.end.character == 9


@pytest.mark.asyncio
async def test_lint_posix_mode(client: LanguageClient):
    uri = "file:///tmp/test.sh"
    client.text_document_did_open(
        DidOpenTextDocumentParams(
            text_document=TextDocumentItem(
                uri=uri,
                language_id="sh",
                version=0,
                text="#!/bin/sh\nif [ $EUID = 0 ]; then\necho '$foo' >(tee bar)\nfi\n",
            )
        )
    )
    await client.wait_for_notification(TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    codes = {diag.code for diags in client.diagnostics.values() for diag in diags}
    assert "SC3001" in codes
    assert "SC3028" in codes
    assert "SC2016" in codes


@pytest.mark.asyncio
async def test_fix_unquoted_variable(client: LanguageClient):
    uri = "file:///tmp/test.sh"
    client.text_document_did_open(
        DidOpenTextDocumentParams(
            text_document=TextDocumentItem(
                uri=uri,
                language_id="sh",
                version=0,
                text="#!/bin/sh\necho $1\n",
            )
        )
    )
    await client.wait_for_notification(TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    diagnostic = client.diagnostics[uri][0]
    assert diagnostic.data is not None
    assert "actions" in diagnostic.data

    actions = await asyncio.wrap_future(
        client.text_document_code_action(
            CodeActionParams(
                text_document=TextDocumentIdentifier(uri=uri),
                range=diagnostic.range,
                context=CodeActionContext(diagnostics=[diagnostic]),
            )
        )
    )
    assert actions is not None and len(actions) == 2
    fix = [a for a in actions if "Apply fix" in a.title]
    assert len(fix) == 1
    action = fix[0]
    assert isinstance(action, CodeAction)
    assert action.kind == "quickfix"
    assert action.edit is not None and action.edit.changes is not None
    assert uri in action.edit.changes and len(action.edit.changes[uri]) == 2
    changes = action.edit.changes[uri]
    assert changes[0].range.start.line == 1 and changes[0].range.start.character == 5
    assert changes[0].range.end.line == 1 and changes[0].range.end.character == 5
    assert changes[0].new_text == '"'
    assert changes[1].range.start.line == 1 and changes[1].range.start.character == 7
    assert changes[1].range.end.line == 1 and changes[1].range.end.character == 7
    assert changes[1].new_text == '"'


@pytest.mark.asyncio
async def test_fix_no_diagnostic_data(client: LanguageClient):
    uri = "file:///tmp/test.sh"
    client.text_document_did_open(
        DidOpenTextDocumentParams(
            text_document=TextDocumentItem(
                uri=uri,
                language_id="sh",
                version=0,
                text="",
            )
        )
    )
    await client.wait_for_notification(TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    diagnostic = client.diagnostics[uri][0]
    assert diagnostic.code == "SC2148"
    if isinstance(diagnostic.data, dict):
        assert "actions" not in diagnostic.data or not diagnostic.data["actions"]

    actions = await asyncio.wrap_future(
        client.text_document_code_action(
            CodeActionParams(
                text_document=TextDocumentIdentifier(uri=uri),
                range=diagnostic.range,
                context=CodeActionContext(diagnostics=[diagnostic]),
            )
        )
    )
    assert actions is not None and len(actions) == 0


@pytest.mark.asyncio
async def test_fix_disable_for_line(client: LanguageClient):
    uri = "file:///tmp/test.sh"
    text = "#!/bin/sh\n \t  \techo $1\n"
    client.text_document_did_open(
        DidOpenTextDocumentParams(
            text_document=TextDocumentItem(
                uri=uri,
                language_id="sh",
                version=0,
                text=text,
            )
        )
    )
    await client.wait_for_notification(TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    diagnostic = client.diagnostics[uri][0]
    assert diagnostic.code == "SC2086"
    assert isinstance(diagnostic.data, dict)
    assert "actions" in diagnostic.data

    actions = await asyncio.wrap_future(
        client.text_document_code_action(
            CodeActionParams(
                text_document=TextDocumentIdentifier(uri=uri),
                range=diagnostic.range,
                context=CodeActionContext(diagnostics=[diagnostic]),
            )
        )
    )
    assert actions is not None and len(actions) == 2
    disable = [a for a in actions if "Disable SC" in a.title]
    assert len(disable) == 1
    action = disable[0]
    assert isinstance(action, CodeAction)
    assert action.kind == "quickfix"
    assert action.title == "Disable SC2086 for line"
    assert action.edit is not None and action.edit.changes is not None
    assert uri in action.edit.changes and len(action.edit.changes[uri]) == 1
    change = action.edit.changes[uri][0]
    assert change.range.start.line == 1 and change.range.start.character == 0
    assert change.range.end.line == 1 and change.range.end.character == 0
    assert change.new_text == " \t  \t# shellcheck disable=SC2086\n"


@pytest.mark.asyncio
async def test_fix_only_no_quickfix(client: LanguageClient):
    uri = "file:///tmp/test.sh"
    client.text_document_did_open(
        DidOpenTextDocumentParams(
            text_document=TextDocumentItem(
                uri=uri,
                language_id="sh",
                version=0,
                text="#!/bin/sh\necho $1\n",
            )
        )
    )
    await client.wait_for_notification(TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    diagnostic = client.diagnostics[uri][0]
    assert diagnostic.code == "SC2086"

    actions = await asyncio.wrap_future(
        client.text_document_code_action(
            CodeActionParams(
                text_document=TextDocumentIdentifier(uri=uri),
                range=diagnostic.range,
                context=CodeActionContext(
                    diagnostics=[diagnostic],
                    only=["source.organizeImports"],
                ),
            )
        )
    )
    assert actions is not None and len(actions) == 0


@pytest.mark.asyncio
async def test_server_didchange(client: LanguageClient):
    uri = "file:///tmp/test.sh"
    client.text_document_did_open(
        DidOpenTextDocumentParams(
            text_document=TextDocumentItem(
                uri=uri,
                language_id="sh",
                version=0,
                text="#!/bin/sh\necho $1\n",
            )
        )
    )
    await client.wait_for_notification(TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    assert len(client.diagnostics[uri]) > 0
    assert any(d.code == "SC2086" for d in client.diagnostics[uri])

    client.text_document_did_change(
        DidChangeTextDocumentParams(
            text_document=VersionedTextDocumentIdentifier(uri=uri, version=1),
            content_changes=[
                TextDocumentContentChangeWholeDocument(
                    text="#!/bin/sh\necho 'value is $HOME'\n",
                )
            ],
        )
    )
    await client.wait_for_notification(TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    assert len(client.diagnostics[uri]) > 0
    assert any(d.code == "SC2016" for d in client.diagnostics[uri])
    assert not any(d.code == "SC2086" for d in client.diagnostics[uri])


@pytest.mark.asyncio
async def test_server_didchange_clear(client: LanguageClient):
    uri = "file:///tmp/test.sh"
    client.text_document_did_open(
        DidOpenTextDocumentParams(
            text_document=TextDocumentItem(
                uri=uri,
                language_id="sh",
                version=0,
                text="#!/bin/sh\necho $x\necho 'value is $HOME'\n",
            )
        )
    )
    await client.wait_for_notification(TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    codes = {d.code for d in client.diagnostics[uri]}
    assert "SC2086" in codes
    assert "SC2016" in codes

    client.text_document_did_change(
        DidChangeTextDocumentParams(
            text_document=VersionedTextDocumentIdentifier(uri=uri, version=1),
            content_changes=[
                TextDocumentContentChangeWholeDocument(
                    text='#!/bin/sh\necho "hello"\n',
                )
            ],
        )
    )
    await client.wait_for_notification(TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    assert len(client.diagnostics[uri]) == 0


@pytest.mark.asyncio
async def test_server_didchange_debounce(client: LanguageClient):
    uri = "file:///tmp/test.sh"

    count = 0
    real_handler = client.protocol.fm._features[TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS]

    def handler(params):
        nonlocal count
        count += 1
        real_handler(params)

    client.protocol.fm._features[TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS] = handler

    client.text_document_did_open(
        DidOpenTextDocumentParams(
            text_document=TextDocumentItem(
                uri=uri,
                language_id="sh",
                version=0,
                text="#!/bin/sh\necho $1\n",
            )
        )
    )
    await client.wait_for_notification(TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    assert count == 1

    for version in range(1, 10):
        client.text_document_did_change(
            DidChangeTextDocumentParams(
                text_document=VersionedTextDocumentIdentifier(uri=uri, version=version),
                content_changes=[
                    TextDocumentContentChangeWholeDocument(
                        text=f"#!/bin/sh\nv{version}={version}\n",
                    )
                ],
            )
        )

    await client.wait_for_notification(TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    assert len(client.diagnostics[uri]) == 1
    assert client.diagnostics[uri][0].code == "SC2034"
    assert count == 2

    client.protocol.fm._features[TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS] = real_handler


@pytest.mark.asyncio
async def test_server_didsave(client: LanguageClient):
    uri = "file:///tmp/test.sh"
    client.text_document_did_open(
        DidOpenTextDocumentParams(
            text_document=TextDocumentItem(
                uri=uri,
                language_id="sh",
                version=0,
                text="#!/bin/sh\necho hello\n",
            )
        )
    )
    await client.wait_for_notification(TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    assert len(client.diagnostics[uri]) == 0

    client.text_document_did_save(
        DidSaveTextDocumentParams(
            text_document=TextDocumentIdentifier(uri=uri),
            text="#!/bin/sh\necho $1\n",
        )
    )
    await client.wait_for_notification(TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    assert any(d.code == "SC2086" for d in client.diagnostics[uri])


@pytest.mark.asyncio
async def test_server_didclose(client: LanguageClient):
    uri = "file:///tmp/test.sh"
    client.text_document_did_open(
        DidOpenTextDocumentParams(
            text_document=TextDocumentItem(
                uri=uri,
                language_id="sh",
                version=0,
                text="#!/bin/sh\necho $1\n",
            )
        )
    )
    await client.wait_for_notification(TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    assert len(client.diagnostics[uri]) > 0

    client.text_document_did_close(
        DidCloseTextDocumentParams(
            text_document=TextDocumentIdentifier(uri=uri),
        )
    )
    await client.wait_for_notification(TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    assert uri in client.diagnostics
    assert len(client.diagnostics[uri]) == 0


@pytest.mark.asyncio
async def test_server_multiple_files(client: LanguageClient):
    uri_a = "file:///tmp/a.sh"
    uri_b = "file:///tmp/b.sh"
    client.text_document_did_open(
        DidOpenTextDocumentParams(
            text_document=TextDocumentItem(
                uri=uri_a,
                language_id="sh",
                version=0,
                text="#!/bin/sh\necho $1\n",
            )
        )
    )
    client.text_document_did_open(
        DidOpenTextDocumentParams(
            text_document=TextDocumentItem(
                uri=uri_b,
                language_id="sh",
                version=0,
                text="#!/bin/sh\necho hello\n",
            )
        )
    )
    await client.wait_for_notification(TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    await client.wait_for_notification(TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    assert uri_a in client.diagnostics and uri_b in client.diagnostics
    assert any(d.code == "SC2086" for d in client.diagnostics[uri_a])
    assert len(client.diagnostics[uri_b]) == 0

    client.text_document_did_change(
        DidChangeTextDocumentParams(
            text_document=VersionedTextDocumentIdentifier(uri=uri_b, version=1),
            content_changes=[
                TextDocumentContentChangeWholeDocument(
                    text="#!/bin/sh\necho $b\n",
                )
            ],
        )
    )
    await client.wait_for_notification(TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    assert len(client.diagnostics[uri_b]) > 0
    assert any(d.code == "SC2086" for d in client.diagnostics[uri_b])
