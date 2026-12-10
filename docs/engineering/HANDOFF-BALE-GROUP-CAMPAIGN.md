# Bale group campaigns

The campaign preview excluded imported Kavenegar phone numbers that had no recorded Bale campaign consent. A group import describes membership. The CRM uses a separate permission record for each channel.

A full admin can preview and record documented Bale permissions for explicit numbers in an active saved group. The API requires a source reference and an explicit confirmation of the preview. It records the operator, channel and timestamp. Revoked, inactive, ambiguous and out-of-group entries are skipped. Where an eligible number has no CRM record, confirmation creates a minimal contact without starting sales automation. Registration does not send anything.

For Bale only, the campaign preview and send endpoints accept a batch. Each preview targets up to 200 eligible recipients and carries the whole-audience hash and a batch-specific confirmation hash. The React composer walks through the batches manually. The existing provider and single message flow are reused.

The three-file package is in C:/Users/aria/deploy/bale-group-campaign-20261202. Upload the files in binary mode to /home/deploy/kavehmetal-release and run:

```bash
cd /home/deploy/kavehmetal-release && sudo systemd-run --unit=tirexa-bale-group-deploy-20261202 --collect /bin/bash "$PWD/deploy-bale-group-20261202.sh" && sudo journalctl -u tirexa-bale-group-deploy-20261202 -n 40 -f
```

Expected success marker: BALE_CAMPAIGN_DEPLOY_EXIT=0. Deployment checks the archives, backs up touched backend source, and stages the frontend with service ownership and homepage readiness checks. The change needs no database schema migration. No production consent changes or live sends were made.
