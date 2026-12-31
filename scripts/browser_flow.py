"""Chromium integration check for scripts/test_postgres.py --browser."""
import os
import secrets
import socket
from threading import Thread
from time import sleep
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright


def check(page, url, mail, resets):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(7000)
    page.goto(url)
    click, fill, wait = page.click, page.fill, page.wait_for_selector
    username = "studio"
    password = secrets.token_urlsafe(18)
    click(".hero [data-start]")
    fill("#username", username)
    fill("#email", "studio@example.com")
    wait("#invite_code")
    fill("#password", password)
    click("form [type=submit]")
    wait('#invite_code-error:has-text("Enter your beta invite code")')
    fill("#invite_code", "invalid-code")
    click("form [type=submit]")
    wait('#invite_code-error:has-text("Enter a valid beta invite code")')
    fill("#invite_code", os.environ["ENTIVRA_INVITE_CODE"])
    click("form [type=submit]")
    wait('#notice:has-text("Account created")')
    assert page.is_hidden("#invite_code") and not page.input_value("#invite_code")
    fill("#password", password)
    click("form [type=submit]")
    wait(".empty")
    click("#add")
    fill("#username", "BassCipher")
    fill("#description", "Bass transcription and practice tools for musicians.")
    click("form [type=submit]")
    click("#rows button:has-text('BassCipher')")
    wait("#appId")
    aid = int(page.inner_text("#appId").split()[-1])
    click("#featuresTab")
    click("#newRecord")
    page.get_by_label("Feature name").fill("Export")
    page.get_by_label("Code", exact=True).fill("pdf_export")
    click("#details .primary")
    click("#records button:has-text('Edit')")
    page.get_by_label("Feature name").fill("Export PDF")
    click("#details .primary")
    wait("#records h3:has-text('Export PDF')")
    click("#licensesTab")
    click("#newRecord")
    fill("#details input","2020-01-01T10:00")
    click("#details .primary")
    wait("#notice:has-text('future')")
    fill("#details input","")
    click("#details .primary")
    wait("#details textarea[readonly]")
    key = page.input_value("#details textarea")
    assert key.startswith("ENT-")
    click("#details .done")
    wait("#records article")
    assert key not in page.content()

    def authorized():
        result = page.request.post(url+"/entitlements/verify",data={
            "application_id":aid, "license_key":key, "entitlement_code":"pdf_export"})
        assert result.ok
        return result.json()["authorized"]

    assert not authorized()
    click("#records button:has-text('Features')")
    click("#details button:has-text('Assign')")
    wait("#notice:has-text('assigned')")
    assert authorized()
    click("#details button:has-text('Remove')")
    wait("#notice:has-text('removed')")
    assert not authorized()
    click("#details button:has-text('Assign')")
    wait("#notice:has-text('assigned')")
    click("#close")
    wait("#assigned:has-text('1 of 1')")
    for width in (1440,1024,768,390,320):
        page.set_viewport_size({"width":width,"height":900})
        assert page.evaluate("document.documentElement.scrollWidth") == width
        if os.getenv("SCREENSHOT_DIR") and width in (1440,390):
            page.mouse.move(0,0)
            page.screenshot(path=str(Path(os.environ["SCREENSHOT_DIR"])/f"licenses-{width}.png"),full_page=True)
    for action, status, expected in (("Suspend","suspended",False),("Restore","active",True),("Revoke","revoked",False)):
        click(f"#records button:has-text('{action}')")
        click("#details .actions button:last-child")
        wait("#records .badge."+status)
        assert authorized() == expected
    assert not page.locator("#records button:has-text('Restore')").count()
    click("#featuresTab")
    click("#records button:has-text('Delete')")
    click("#details .danger")
    wait("#resourceStatus:has-text('No entitlements')")
    second = page.request.post(url+"/login",data={"username":username,"password":password})
    assert second.ok
    headers = {"Authorization":"Bearer "+second.json()["access_token"]}
    click("#account")
    wait('#sessions span:has-text("This session")')
    click("#sessions button")
    wait('#sessions p:has-text("Session ended")')
    assert page.request.get(url+"/me", headers=headers).status == 401
    wait('#profile:has-text("studio@example.com")')
    assert page.evaluate("document.documentElement.scrollWidth") == 320
    click("#verifyEmail [type=button]")
    wait('#verifyEmail p:has-text("Check your inbox")')
    address, code = mail.call_args.args
    assert address == "studio@example.com"
    fill("#emailCode", code)
    click("#verifyEmail [type=submit]")
    wait('#emailStatus:has-text("Verified")')
    click("#close")
    click("#account")
    wait('#emailStatus:has-text("Verified")')
    assert not page.locator("#verifyEmail").count()
    new = secrets.token_urlsafe(24)
    fill("#currentPass", password)
    fill("#nextPass", new)
    fill("#confirmPass", new+"x")
    click("#changeForm button")
    wait('#changeForm .error:has-text("do not match")')
    fill("#confirmPass", new)
    click("#changeForm button")
    wait('#notice:has-text("Password changed")')
    assert not page.locator("#currentPass").count()
    fill("#password", new)
    click("form [type=submit]")
    wait("#rows button:has-text('BassCipher')")
    click("#logout")
    wait("#signin")
    click("#signin")
    click("#forgot")
    fill("#resetEmail", address)
    click("#recovery .primary")
    wait("#resetCode")
    assert resets.call_args.args[0] == address
    fill("#resetCode", resets.call_args.args[1])
    replacement = secrets.token_urlsafe(24)
    fill("#resetNew", replacement)
    fill("#resetConfirm", replacement)
    click("#recovery .primary")
    wait('#notice:has-text("Password reset")')
    fill("#username", username)
    fill("#password", replacement)
    click("form [type=submit]")
    wait("#rows button:has-text('BassCipher')")
    import pyotp
    click("#account")
    click("#factorSettings button")
    fill("#proof-password",replacement)
    click("#accountAction button")
    wait("#manualSeed")
    assert page.locator("#accountAction img").evaluate("img => img.decode().then(() => img.naturalWidth > 0)")
    seed = page.inner_text("#manualSeed")
    fill("#proof-code",pyotp.TOTP(seed).now())
    click("#accountAction button")
    wait("#backupCodes")
    backups = page.inner_text("#backupCodes").splitlines()
    assert len(backups) == 8
    click("#details .primary")
    fill("#username",username)
    fill("#password",replacement)
    click("form [type=submit]")
    fill("#loginCode",backups[0])
    click("form [type=submit]")
    wait("#rows button:has-text('BassCipher')")
    click("#account")
    click("#deleteAccount")
    fill("#proof-password",replacement)
    fill("#proof-confirmation","DELETE studio")
    fill("#proof-code",backups[1])
    click("#accountAction .danger")
    wait('#notice:has-text("Account deleted")')
    assert page.is_hidden("#live")
    assert not errors, errors
    print("Browser workflow passed")


def main():
    if os.getenv("ENTIVRA_DISPOSABLE_RUN") != "1" or os.getenv("DB_HOST") != "127.0.0.1":
        raise RuntimeError("Use scripts/test_postgres.py --browser")
    with socket.socket() as sock, sync_playwright() as pw:
        sock.bind(("127.0.0.1",0))
        server = uvicorn.Server(uvicorn.Config("backend.main:app", log_level="warning"))
        thread = Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                sleep(.05)
            assert server.started
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
            from unittest.mock import patch
            with (patch("backend.verification.send_code") as mail,
                  patch("backend.recovery.deliver") as resets,
                  patch.dict(os.environ, {"RESEND_API_KEY":"test", "ENTIVRA_EMAIL_FROM":"test@example.com"})):
                check(browser.new_page(), f"http://127.0.0.1:{sock.getsockname()[1]}", mail, resets)
            browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=10)


if __name__ == "__main__":
    main()
