import config from './playwright.full.config.mjs';
export default { ...config, testDir: './diagnosis', projects: [config.projects[0]],
  reporter: [['./safe-reporter.cjs', { mode: 'diagnose' }]], outputDir: '../work/browser-diagnose' };
