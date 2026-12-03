# Граф зависимостей v1.1

Сгенерировано из tickets.json. Стрелка: обязательная зависимость → задача. Волны не равны неделям; длина пути не определяет календарный срок.

```mermaid
flowchart LR
  G0["Архитектура и тестовый контур"]
  G1["Первый живой Copilot"]
  G2["Интеллектуальное ядро и контроль"]
  G3["Первый работающий Builder"]
  G4["Закрытый пилот"]
  G5["Полный промышленный выпуск"]
  G0 --> G1
  G1 --> G2
  G1 --> G3
  G2 --> G4
  G3 --> G4
  G4 --> G5
```

Рёбра — только подтверждённые зависимости контрольных задач, с удалением транзитивных связей. G2 и G3 могут развиваться параллельно после своих общих зависимостей.

## Вычисленные волны

1. [AIH-001](backlog/issues/AIH-001.md)
2. [AIH-002](backlog/issues/AIH-002.md), [AIH-003](backlog/issues/AIH-003.md)
3. [AIH-004](backlog/issues/AIH-004.md)
4. [AIH-005](backlog/issues/AIH-005.md), [AIH-006](backlog/issues/AIH-006.md)
5. [AIH-007](backlog/issues/AIH-007.md), [AIH-008](backlog/issues/AIH-008.md), [AIH-030](backlog/issues/AIH-030.md)
6. [AIH-009](backlog/issues/AIH-009.md), [AIH-011](backlog/issues/AIH-011.md), [AIH-014](backlog/issues/AIH-014.md), [AIH-023](backlog/issues/AIH-023.md), [AIH-063](backlog/issues/AIH-063.md)
7. [AIH-010](backlog/issues/AIH-010.md), [AIH-012](backlog/issues/AIH-012.md), [AIH-013](backlog/issues/AIH-013.md), [AIH-015](backlog/issues/AIH-015.md), [AIH-016](backlog/issues/AIH-016.md), [AIH-024](backlog/issues/AIH-024.md)
8. [AIH-017](backlog/issues/AIH-017.md), [AIH-025](backlog/issues/AIH-025.md), [AIH-026](backlog/issues/AIH-026.md), [AIH-027](backlog/issues/AIH-027.md), [AIH-045](backlog/issues/AIH-045.md)
9. [AIH-018](backlog/issues/AIH-018.md), [AIH-028](backlog/issues/AIH-028.md), [AIH-031](backlog/issues/AIH-031.md), [AIH-046](backlog/issues/AIH-046.md)
10. [AIH-019](backlog/issues/AIH-019.md), [AIH-029](backlog/issues/AIH-029.md), [AIH-032](backlog/issues/AIH-032.md), [AIH-033](backlog/issues/AIH-033.md), [AIH-034](backlog/issues/AIH-034.md), [AIH-038](backlog/issues/AIH-038.md), [AIH-048](backlog/issues/AIH-048.md), [AIH-055](backlog/issues/AIH-055.md), [AIH-064](backlog/issues/AIH-064.md), [AIH-066](backlog/issues/AIH-066.md)
11. [AIH-020](backlog/issues/AIH-020.md), [AIH-021](backlog/issues/AIH-021.md), [AIH-035](backlog/issues/AIH-035.md), [AIH-037](backlog/issues/AIH-037.md), [AIH-049](backlog/issues/AIH-049.md), [AIH-056](backlog/issues/AIH-056.md), [AIH-058](backlog/issues/AIH-058.md)
12. [AIH-022](backlog/issues/AIH-022.md), [AIH-036](backlog/issues/AIH-036.md), [AIH-054](backlog/issues/AIH-054.md), [AIH-067](backlog/issues/AIH-067.md)
13. [AIH-060](backlog/issues/AIH-060.md), [AIH-065](backlog/issues/AIH-065.md), [AIH-068](backlog/issues/AIH-068.md)
14. [AIH-039](backlog/issues/AIH-039.md)
15. [AIH-040](backlog/issues/AIH-040.md)
16. [AIH-041](backlog/issues/AIH-041.md)
17. [AIH-042](backlog/issues/AIH-042.md)
18. [AIH-043](backlog/issues/AIH-043.md), [AIH-044](backlog/issues/AIH-044.md), [AIH-047](backlog/issues/AIH-047.md), [AIH-050](backlog/issues/AIH-050.md), [AIH-069](backlog/issues/AIH-069.md)
19. [AIH-051](backlog/issues/AIH-051.md), [AIH-052](backlog/issues/AIH-052.md), [AIH-053](backlog/issues/AIH-053.md), [AIH-072](backlog/issues/AIH-072.md)
20. [AIH-057](backlog/issues/AIH-057.md), [AIH-070](backlog/issues/AIH-070.md)
21. [AIH-059](backlog/issues/AIH-059.md)
22. [AIH-061](backlog/issues/AIH-061.md)
23. [AIH-071](backlog/issues/AIH-071.md)
24. [AIH-062](backlog/issues/AIH-062.md)

## Полный граф

```mermaid
flowchart TD
  AIH001
  AIH002
  AIH003
  AIH004
  AIH005
  AIH006
  AIH007
  AIH008
  AIH009
  AIH010
  AIH011
  AIH012
  AIH013
  AIH014
  AIH015
  AIH016
  AIH017
  AIH018
  AIH019
  AIH020
  AIH021
  AIH022
  AIH023
  AIH024
  AIH025
  AIH026
  AIH027
  AIH028
  AIH029
  AIH030
  AIH031
  AIH032
  AIH033
  AIH034
  AIH035
  AIH036
  AIH037
  AIH038
  AIH039
  AIH040
  AIH041
  AIH042
  AIH043
  AIH044
  AIH045
  AIH046
  AIH047
  AIH048
  AIH049
  AIH050
  AIH051
  AIH052
  AIH053
  AIH054
  AIH055
  AIH056
  AIH057
  AIH058
  AIH059
  AIH060
  AIH061
  AIH062
  AIH063
  AIH064
  AIH065
  AIH066
  AIH067
  AIH068
  AIH069
  AIH070
  AIH071
  AIH072
  AIH001 --> AIH002
  AIH001 --> AIH003
  AIH001 --> AIH004
  AIH002 --> AIH004
  AIH002 --> AIH005
  AIH004 --> AIH005
  AIH001 --> AIH006
  AIH003 --> AIH006
  AIH004 --> AIH006
  AIH004 --> AIH007
  AIH006 --> AIH007
  AIH004 --> AIH008
  AIH006 --> AIH008
  AIH008 --> AIH009
  AIH007 --> AIH010
  AIH008 --> AIH010
  AIH009 --> AIH010
  AIH007 --> AIH011
  AIH008 --> AIH011
  AIH008 --> AIH012
  AIH011 --> AIH012
  AIH006 --> AIH013
  AIH011 --> AIH013
  AIH002 --> AIH014
  AIH006 --> AIH014
  AIH007 --> AIH014
  AIH003 --> AIH015
  AIH014 --> AIH015
  AIH004 --> AIH016
  AIH007 --> AIH016
  AIH009 --> AIH016
  AIH014 --> AIH016
  AIH008 --> AIH017
  AIH014 --> AIH017
  AIH015 --> AIH017
  AIH016 --> AIH017
  AIH007 --> AIH018
  AIH008 --> AIH018
  AIH010 --> AIH018
  AIH016 --> AIH018
  AIH024 --> AIH018
  AIH026 --> AIH018
  AIH027 --> AIH018
  AIH015 --> AIH019
  AIH018 --> AIH019
  AIH013 --> AIH020
  AIH014 --> AIH020
  AIH015 --> AIH020
  AIH016 --> AIH020
  AIH017 --> AIH020
  AIH018 --> AIH020
  AIH019 --> AIH020
  AIH010 --> AIH021
  AIH018 --> AIH021
  AIH019 --> AIH021
  AIH004 --> AIH022
  AIH008 --> AIH022
  AIH021 --> AIH022
  AIH027 --> AIH022
  AIH002 --> AIH023
  AIH004 --> AIH023
  AIH007 --> AIH023
  AIH009 --> AIH024
  AIH023 --> AIH024
  AIH023 --> AIH025
  AIH024 --> AIH025
  AIH030 --> AIH025
  AIH007 --> AIH026
  AIH008 --> AIH026
  AIH016 --> AIH026
  AIH007 --> AIH027
  AIH008 --> AIH027
  AIH016 --> AIH027
  AIH015 --> AIH028
  AIH027 --> AIH028
  AIH030 --> AIH028
  AIH007 --> AIH029
  AIH011 --> AIH029
  AIH027 --> AIH029
  AIH028 --> AIH029
  AIH002 --> AIH030
  AIH006 --> AIH030
  AIH002 --> AIH031
  AIH007 --> AIH031
  AIH011 --> AIH031
  AIH027 --> AIH031
  AIH030 --> AIH031
  AIH002 --> AIH032
  AIH031 --> AIH032
  AIH002 --> AIH033
  AIH031 --> AIH033
  AIH002 --> AIH034
  AIH031 --> AIH034
  AIH002 --> AIH035
  AIH031 --> AIH035
  AIH032 --> AIH035
  AIH031 --> AIH036
  AIH035 --> AIH036
  AIH031 --> AIH037
  AIH034 --> AIH037
  AIH007 --> AIH038
  AIH012 --> AIH038
  AIH031 --> AIH038
  AIH018 --> AIH039
  AIH020 --> AIH039
  AIH026 --> AIH039
  AIH028 --> AIH039
  AIH030 --> AIH039
  AIH031 --> AIH039
  AIH065 --> AIH039
  AIH033 --> AIH040
  AIH039 --> AIH040
  AIH005 --> AIH041
  AIH011 --> AIH041
  AIH031 --> AIH041
  AIH040 --> AIH041
  AIH011 --> AIH042
  AIH029 --> AIH042
  AIH031 --> AIH042
  AIH040 --> AIH042
  AIH041 --> AIH042
  AIH033 --> AIH043
  AIH035 --> AIH043
  AIH036 --> AIH043
  AIH037 --> AIH043
  AIH042 --> AIH043
  AIH032 --> AIH044
  AIH033 --> AIH044
  AIH034 --> AIH044
  AIH035 --> AIH044
  AIH036 --> AIH044
  AIH037 --> AIH044
  AIH038 --> AIH044
  AIH042 --> AIH044
  AIH007 --> AIH045
  AIH010 --> AIH045
  AIH013 --> AIH045
  AIH030 --> AIH046
  AIH045 --> AIH046
  AIH010 --> AIH047
  AIH011 --> AIH047
  AIH012 --> AIH047
  AIH029 --> AIH047
  AIH042 --> AIH047
  AIH046 --> AIH047
  AIH024 --> AIH048
  AIH030 --> AIH048
  AIH045 --> AIH048
  AIH046 --> AIH048
  AIH026 --> AIH049
  AIH028 --> AIH049
  AIH034 --> AIH049
  AIH045 --> AIH049
  AIH013 --> AIH050
  AIH020 --> AIH050
  AIH026 --> AIH050
  AIH033 --> AIH050
  AIH034 --> AIH050
  AIH042 --> AIH050
  AIH016 --> AIH051
  AIH027 --> AIH051
  AIH032 --> AIH051
  AIH035 --> AIH051
  AIH036 --> AIH051
  AIH050 --> AIH051
  AIH011 --> AIH052
  AIH029 --> AIH052
  AIH032 --> AIH052
  AIH034 --> AIH052
  AIH050 --> AIH052
  AIH022 --> AIH053
  AIH025 --> AIH053
  AIH026 --> AIH053
  AIH027 --> AIH053
  AIH029 --> AIH053
  AIH047 --> AIH053
  AIH066 --> AIH053
  AIH068 --> AIH053
  AIH045 --> AIH054
  AIH048 --> AIH054
  AIH049 --> AIH054
  AIH007 --> AIH055
  AIH016 --> AIH055
  AIH027 --> AIH055
  AIH028 --> AIH055
  AIH030 --> AIH055
  AIH031 --> AIH055
  AIH027 --> AIH056
  AIH029 --> AIH056
  AIH030 --> AIH056
  AIH038 --> AIH056
  AIH005 --> AIH057
  AIH020 --> AIH057
  AIH024 --> AIH057
  AIH028 --> AIH057
  AIH040 --> AIH057
  AIH044 --> AIH057
  AIH065 --> AIH057
  AIH072 --> AIH057
  AIH007 --> AIH058
  AIH016 --> AIH058
  AIH017 --> AIH058
  AIH027 --> AIH058
  AIH028 --> AIH058
  AIH029 --> AIH058
  AIH031 --> AIH058
  AIH043 --> AIH059
  AIH044 --> AIH059
  AIH047 --> AIH059
  AIH057 --> AIH059
  AIH058 --> AIH059
  AIH065 --> AIH059
  AIH066 --> AIH059
  AIH067 --> AIH059
  AIH068 --> AIH059
  AIH069 --> AIH059
  AIH072 --> AIH059
  AIH004 --> AIH060
  AIH008 --> AIH060
  AIH009 --> AIH060
  AIH010 --> AIH060
  AIH021 --> AIH060
  AIH022 --> AIH060
  AIH024 --> AIH060
  AIH003 --> AIH061
  AIH012 --> AIH061
  AIH013 --> AIH061
  AIH059 --> AIH061
  AIH060 --> AIH061
  AIH048 --> AIH062
  AIH049 --> AIH062
  AIH050 --> AIH062
  AIH051 --> AIH062
  AIH052 --> AIH062
  AIH053 --> AIH062
  AIH054 --> AIH062
  AIH055 --> AIH062
  AIH057 --> AIH062
  AIH058 --> AIH062
  AIH059 --> AIH062
  AIH060 --> AIH062
  AIH061 --> AIH062
  AIH063 --> AIH062
  AIH069 --> AIH062
  AIH070 --> AIH062
  AIH071 --> AIH062
  AIH004 --> AIH063
  AIH007 --> AIH063
  AIH008 --> AIH063
  AIH030 --> AIH063
  AIH005 --> AIH064
  AIH010 --> AIH064
  AIH013 --> AIH064
  AIH014 --> AIH064
  AIH015 --> AIH064
  AIH016 --> AIH064
  AIH017 --> AIH064
  AIH027 --> AIH064
  AIH045 --> AIH064
  AIH046 --> AIH064
  AIH010 --> AIH065
  AIH011 --> AIH065
  AIH018 --> AIH065
  AIH019 --> AIH065
  AIH020 --> AIH065
  AIH021 --> AIH065
  AIH022 --> AIH065
  AIH024 --> AIH065
  AIH026 --> AIH065
  AIH027 --> AIH065
  AIH028 --> AIH065
  AIH064 --> AIH065
  AIH007 --> AIH066
  AIH014 --> AIH066
  AIH015 --> AIH066
  AIH017 --> AIH066
  AIH026 --> AIH066
  AIH027 --> AIH066
  AIH045 --> AIH066
  AIH046 --> AIH066
  AIH007 --> AIH067
  AIH012 --> AIH067
  AIH018 --> AIH067
  AIH019 --> AIH067
  AIH020 --> AIH067
  AIH028 --> AIH067
  AIH045 --> AIH067
  AIH046 --> AIH067
  AIH007 --> AIH068
  AIH022 --> AIH068
  AIH024 --> AIH068
  AIH025 --> AIH068
  AIH027 --> AIH068
  AIH045 --> AIH068
  AIH046 --> AIH068
  AIH005 --> AIH069
  AIH032 --> AIH069
  AIH033 --> AIH069
  AIH034 --> AIH069
  AIH035 --> AIH069
  AIH036 --> AIH069
  AIH037 --> AIH069
  AIH042 --> AIH069
  AIH013 --> AIH070
  AIH034 --> AIH070
  AIH036 --> AIH070
  AIH050 --> AIH070
  AIH052 --> AIH070
  AIH065 --> AIH070
  AIH069 --> AIH070
  AIH048 --> AIH071
  AIH049 --> AIH071
  AIH050 --> AIH071
  AIH051 --> AIH071
  AIH052 --> AIH071
  AIH053 --> AIH071
  AIH054 --> AIH071
  AIH055 --> AIH071
  AIH058 --> AIH071
  AIH061 --> AIH071
  AIH063 --> AIH071
  AIH066 --> AIH071
  AIH067 --> AIH071
  AIH068 --> AIH071
  AIH070 --> AIH071
  AIH033 --> AIH072
  AIH034 --> AIH072
  AIH039 --> AIH072
  AIH040 --> AIH072
  AIH041 --> AIH072
  AIH042 --> AIH072
  AIH047 --> AIH072
  AIH064 --> AIH072
  AIH065 --> AIH072
```
