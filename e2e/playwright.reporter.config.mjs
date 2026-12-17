export default { testDir: './reporter-fixtures', workers: 1, retries: 0, forbidOnly: true,
  timeout: 1500, reporter: [['./reporter-fixture-reporter.cjs']],
  outputDir: '../work/reporter-regression/output' };
