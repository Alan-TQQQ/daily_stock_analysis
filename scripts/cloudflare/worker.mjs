const reportCron = '0 11 * * 1-5';
const taipeiOffset = 8 * 60 * 60 * 1000;

export default {
  async scheduled(event, env) {
    if (!/^[\w.-]+\/[\w.-]+$/.test(env.GITHUB_REPOSITORY || '')) {
      throw new Error('GITHUB_REPOSITORY must identify one GitHub repository');
    }
    if (!env.GITHUB_ACTIONS_TOKEN) {
      throw new Error('Missing Cloudflare secret GITHUB_ACTIONS_TOKEN');
    }
    if (env.PROBE_ONLY !== 'true' && env.PROBE_ONLY !== 'false') {
      throw new Error('PROBE_ONLY must be true or false');
    }

    const probe = env.PROBE_ONLY === 'true';
    const scheduledTaipei = new Date(event.scheduledTime + taipeiOffset);
    const currentTaipei = new Date(Date.now() + taipeiOffset);
    const reportDate = scheduledTaipei.toISOString().slice(0, 10);
    if (!probe && (event.cron !== reportCron ||
        scheduledTaipei.getUTCDay() === 0 || scheduledTaipei.getUTCDay() === 6 ||
        scheduledTaipei.getUTCHours() !== 19 || scheduledTaipei.getUTCMinutes() !== 0 ||
        currentTaipei.toISOString().slice(0, 10) !== reportDate)) {
      throw new Error('Schedule does not match the current Taipei weekday at 19:00');
    }

    const [owner, repo] = env.GITHUB_REPOSITORY.split('/');
    const endpoint = `https://api.github.com/repos/${owner}/${repo}/actions/workflows/00-daily-analysis.yml/dispatches`;
    const response = await fetch(endpoint, {
      method: 'POST',
      redirect: 'error',
      headers: {
        'Accept': 'application/vnd.github+json',
        'Authorization': `Bearer ${env.GITHUB_ACTIONS_TOKEN}`,
        'Content-Type': 'application/json',
        'User-Agent': 'stock-report-cloud-scheduler',
        'X-GitHub-Api-Version': '2026-03-10',
      },
      body: JSON.stringify({
        ref: env.GITHUB_REF || 'main',
        inputs: {
          mode: probe ? 'schedule-probe' : 'full',
          force_run: false,
          ...(probe ? {} : {
            cloud_scheduler: 'cloudflare',
            cloud_schedule_date: reportDate,
          }),
        },
      }),
    });
    if (!response.ok) {
      throw new Error(`GitHub rejected workflow dispatch (HTTP ${response.status})`);
    }
    const result = response.status === 200 ? await response.json() : {};
    console.log(JSON.stringify({
      action: probe ? 'github_schedule_probe_accepted' : 'github_report_dispatch_accepted',
      reportDate,
      scheduledAtUtc: new Date(event.scheduledTime).toISOString(),
      workflowRunId: result.workflow_run_id || null,
    }));
  },
};
