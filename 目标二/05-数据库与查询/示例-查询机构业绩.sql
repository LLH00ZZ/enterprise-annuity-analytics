-- 查询 2025Q1 招商基金单一计划固定收益类的本年以来业绩与原表出处。
-- 修改 WHERE 中的五个筛选条件即可查询其他机构或类别。未发布时只返回应核状态与归档路径。
SELECT c.report_q, m.short_name, c.period_start, c.period_end,
       c.plan_type, c.portfolio_type, c.return_kind,
       c.state, p.sample_count, p.sample_assets_wan, p.return_pct,
       c.report_id, COALESCE(e.path, v.path) AS report_path,
       e.page, e.table_no, e.row_no, e.col_no
FROM coverage AS c
JOIN manager AS m ON m.manager_id = c.manager_id
LEFT JOIN performance AS p ON p.record_id = c.record_id
LEFT JOIN field_trace AS e ON e.record_id = p.record_id
                          AND e.field_name = 'return_pct' AND e.status = 'ACTIVE'
LEFT JOIN report_version AS v ON v.report_id = c.report_id
    AND v.version = (SELECT MAX(r.version) FROM report_version AS r
                     WHERE r.report_id = c.report_id)
WHERE c.report_q = '2025Q1'
  AND c.manager_id = 'M06'
  AND c.plan_type = 'SINGLE'
  AND c.portfolio_type = 'FI'
  AND c.return_kind = 'YTD';
