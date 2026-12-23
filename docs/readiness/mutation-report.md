<!-- First full run, 2026-12-23: project image safariops/api:dev, mutmut 3.10, the CI job's commands with ./src staged (uncommitted change at the time, pushed with it). CI artifacts replace this from the next nightly run. -->

# Mutation testing

**PASS**: score 75.7 % on 1358 mutants (target >= 70 %).

| Outcome | Count |
|---|---|
| check_was_interrupted_by_user | 0 |
| killed | 1028 |
| no_tests | 40 |
| segfault | 0 |
| skipped | 0 |
| survived | 290 |
| suspicious | 0 |
| timeout | 0 |
| total | 1358 |

## Surviving mutants

| Mutant | Decision |
|---|---|
| `holidayops_core.rules.engine.xǁCampInfoǁclosed_nights__mutmut_8` | **undecided** |
| `holidayops_core.rules.engine.xǁRulesOutcomeǁraise_priority__mutmut_5` | **undecided** |
| `holidayops_core.rules.engine.x_evaluate__mutmut_16` | **undecided** |
| `holidayops_core.rules.engine.x_evaluate__mutmut_18` | **undecided** |
| `holidayops_core.rules.engine.x_evaluate__mutmut_74` | **undecided** |
| `holidayops_core.rules.engine.x_evaluate__mutmut_78` | **undecided** |
| `holidayops_core.rules.engine.x_evaluate__mutmut_87` | **undecided** |
| `holidayops_core.rules.engine.x_evaluate__mutmut_88` | **undecided** |
| `holidayops_core.rules.engine.x_evaluate__mutmut_89` | **undecided** |
| `holidayops_core.rules.engine.x__booking_rules__mutmut_5` | **undecided** |
| `holidayops_core.rules.engine.x__booking_rules__mutmut_6` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_17` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_18` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_26` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_27` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_28` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_29` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_30` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_31` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_32` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_37` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_38` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_39` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_40` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_41` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_42` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_43` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_44` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_56` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_57` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_62` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_63` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_64` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_66` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_67` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_68` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_71` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_72` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_73` | **undecided** |
| `holidayops_core.rules.engine.x__reference_rules__mutmut_74` | **undecided** |
| `holidayops_core.rules.engine.x__stay_rules__mutmut_23` | **undecided** |
| `holidayops_core.rules.engine.x__stay_rules__mutmut_26` | **undecided** |
| `holidayops_core.rules.engine.x__stay_rules__mutmut_36` | **undecided** |
| `holidayops_core.rules.engine.x__stay_rules__mutmut_40` | **undecided** |
| `holidayops_core.rules.engine.x__stay_rules__mutmut_43` | **undecided** |
| `holidayops_core.rules.engine.x__stay_rules__mutmut_44` | **undecided** |
| `holidayops_core.rules.engine.x__stay_rules__mutmut_45` | **undecided** |
| `holidayops_core.rules.engine.x__grounding_rules__mutmut_5` | **undecided** |
| `holidayops_core.rules.engine.x__grounding_rules__mutmut_19` | **undecided** |
| `holidayops_core.rules.engine.x__grounding_rules__mutmut_20` | **undecided** |
| `holidayops_core.rules.engine.x__grounding_rules__mutmut_25` | **undecided** |
| `holidayops_core.rules.engine.x__grounding_rules__mutmut_33` | **undecided** |
| `holidayops_core.rules.engine.x__grounding_rules__mutmut_34` | **undecided** |
| `holidayops_core.rules.engine.x__grounding_rules__mutmut_38` | **undecided** |
| `holidayops_core.rules.engine.x__grounding_rules__mutmut_47` | **undecided** |
| `holidayops_core.rules.engine.x__grounding_rules__mutmut_50` | **undecided** |
| `holidayops_core.rules.engine.x__grounding_rules__mutmut_54` | **undecided** |
| `holidayops_core.rules.engine.x__fnb_notes__mutmut_4` | **undecided** |
| `holidayops_core.rules.engine.x__fnb_notes__mutmut_6` | **undecided** |
| `holidayops_core.rules.engine.x__fnb_notes__mutmut_10` | **undecided** |
| `holidayops_core.rules.engine.x__fnb_notes__mutmut_19` | **undecided** |
| `holidayops_core.rules.engine.x__fnb_notes__mutmut_22` | **undecided** |
| `holidayops_core.rules.engine.x__fnb_notes__mutmut_26` | **undecided** |
| `holidayops_core.rules.engine.x__fnb_notes__mutmut_33` | **undecided** |
| `holidayops_core.rules.engine.x__fnb_notes__mutmut_35` | **undecided** |
| `holidayops_core.rules.engine.x__fnb_notes__mutmut_37` | **undecided** |
| `holidayops_core.rules.engine.x__fnb_notes__mutmut_39` | **undecided** |
| `holidayops_core.rules.engine.x__fnb_notes__mutmut_41` | **undecided** |
| `holidayops_core.rules.engine.x__enrichment_rules__mutmut_6` | **undecided** |
| `holidayops_core.rules.engine.x__enrichment_rules__mutmut_19` | **undecided** |
| `holidayops_core.rules.engine.x__enrichment_rules__mutmut_20` | **undecided** |
| `holidayops_core.rules.engine.x__enrichment_rules__mutmut_25` | **undecided** |
| `holidayops_core.rules.engine.x__enrichment_rules__mutmut_26` | **undecided** |
| `holidayops_core.rules.engine.x__enrichment_rules__mutmut_27` | **undecided** |
| `holidayops_core.rules.engine.x__enrichment_rules__mutmut_28` | **undecided** |
| `holidayops_core.rules.engine.x__enrichment_rules__mutmut_31` | **undecided** |
| `holidayops_core.rules.engine.x__enrichment_rules__mutmut_41` | **undecided** |
| `holidayops_core.rules.engine.x__enrichment_rules__mutmut_42` | **undecided** |
| `holidayops_core.rules.engine.x__enrichment_rules__mutmut_44` | **undecided** |
| `holidayops_core.rules.engine.x__enrichment_rules__mutmut_49` | **undecided** |
| `holidayops_core.rules.engine.x__enrichment_rules__mutmut_50` | **undecided** |
| `holidayops_core.rules.engine.x__consistency_rules__mutmut_18` | **undecided** |
| `holidayops_core.rules.engine.x__consistency_rules__mutmut_19` | **undecided** |
| `holidayops_core.rules.engine.x__consistency_rules__mutmut_27` | **undecided** |
| `holidayops_core.rules.engine.x__consistency_rules__mutmut_28` | **undecided** |
| `holidayops_core.rules.engine.x__consistency_rules__mutmut_44` | **undecided** |
| `holidayops_core.rules.engine.x__consistency_rules__mutmut_45` | **undecided** |
| `holidayops_core.rules.engine.x__consistency_rules__mutmut_53` | **undecided** |
| `holidayops_core.rules.engine.x__consistency_rules__mutmut_54` | **undecided** |
| `holidayops_core.rules.engine.x__schema_vocabulary_rule__mutmut_4` | **undecided** |
| `holidayops_core.rules.engine.x__schema_vocabulary_rule__mutmut_5` | **undecided** |
| `holidayops_core.rules.engine.x__schema_vocabulary_rule__mutmut_6` | **undecided** |
| `holidayops_core.rules.engine.x__schema_vocabulary_rule__mutmut_7` | **undecided** |
| `holidayops_core.rules.engine.x__schema_vocabulary_rule__mutmut_8` | **undecided** |
| `holidayops_core.rules.engine.x__schema_vocabulary_rule__mutmut_20` | **undecided** |
| `holidayops_core.rules.engine.x__schema_vocabulary_rule__mutmut_21` | **undecided** |
| `holidayops_core.rules.engine.x__schema_vocabulary_rule__mutmut_24` | **undecided** |
| `holidayops_core.rules.engine.x__schema_vocabulary_rule__mutmut_25` | **undecided** |
| `holidayops_core.rules.engine.x__schema_vocabulary_rule__mutmut_37` | **undecided** |
| `holidayops_core.rules.engine.x__schema_vocabulary_rule__mutmut_43` | **undecided** |
| `holidayops_core.rules.engine.x__schema_vocabulary_rule__mutmut_44` | **undecided** |
| `holidayops_core.rules.engine.x__schema_vocabulary_rule__mutmut_45` | **undecided** |
| `holidayops_core.rules.engine.x__schema_vocabulary_rule__mutmut_46` | **undecided** |
| `holidayops_core.rules.engine.x__health_safety_net__mutmut_2` | **undecided** |
| `holidayops_core.rules.engine.x__health_safety_net__mutmut_17` | **undecided** |
| `holidayops_core.rules.engine.x__health_safety_net__mutmut_18` | **undecided** |
| `holidayops_core.rules.engine.x__health_safety_net__mutmut_21` | **undecided** |
| `holidayops_core.rules.engine.x__health_safety_net__mutmut_22` | **undecided** |
| `holidayops_core.rules.engine.x__health_safety_net__mutmut_25` | **undecided** |
| `holidayops_core.rules.engine.x__health_safety_net__mutmut_26` | **undecided** |
| `holidayops_core.rules.engine.x__health_safety_net__mutmut_27` | **undecided** |
| `holidayops_core.rules.engine.x__health_safety_net__mutmut_28` | **undecided** |
| `holidayops_core.rules.engine.x__health_safety_net__mutmut_32` | **undecided** |
| `holidayops_core.rules.engine.x__health_safety_net__mutmut_33` | **undecided** |
| `holidayops_core.rules.engine.x__health_safety_net__mutmut_36` | **undecided** |
| `holidayops_core.rules.engine.x__health_safety_net__mutmut_37` | **undecided** |
| `holidayops_core.rules.engine.x__health_safety_net__mutmut_40` | **undecided** |
| `holidayops_core.rules.engine.x__health_safety_net__mutmut_41` | **undecided** |
| `holidayops_core.rules.engine.x__health_safety_net__mutmut_42` | **undecided** |
| `holidayops_core.rules.engine.x__health_safety_net__mutmut_43` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_3` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_4` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_5` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_6` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_7` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_8` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_9` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_10` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_11` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_12` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_13` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_14` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_15` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_16` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_17` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_18` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_19` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_20` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_21` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_22` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_23` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_24` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_25` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_26` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_27` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_28` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_29` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_30` | **undecided** |
| `holidayops_core.rules.engine.x__injection_rule__mutmut_31` | **undecided** |
| `holidayops_core.rules.engine.x__health_filter_rules__mutmut_7` | **undecided** |
| `holidayops_core.rules.engine.x__health_filter_rules__mutmut_12` | **undecided** |
| `holidayops_core.rules.engine.x__health_filter_rules__mutmut_16` | **undecided** |
| `holidayops_core.rules.engine.x__health_filter_rules__mutmut_22` | **undecided** |
| `holidayops_core.rules.engine.x__health_filter_rules__mutmut_23` | **undecided** |
| `holidayops_core.rules.engine.x__health_filter_rules__mutmut_24` | **undecided** |
| `holidayops_core.rules.engine.x__health_filter_rules__mutmut_29` | **undecided** |
| `holidayops_core.rules.engine.x__health_filter_rules__mutmut_30` | **undecided** |
| `holidayops_core.rules.engine.x__health_filter_rules__mutmut_31` | **undecided** |
| `holidayops_core.rules.engine.x__health_filter_rules__mutmut_33` | **undecided** |
| `holidayops_core.rules.engine.x__health_filter_rules__mutmut_34` | **undecided** |
| `holidayops_core.rules.engine.x__health_filter_rules__mutmut_35` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_4` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_5` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_6` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_8` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_9` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_10` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_13` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_14` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_15` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_16` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_17` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_20` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_21` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_22` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_24` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_25` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_26` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_29` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_30` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_31` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_32` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_34` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_37` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_38` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_39` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_41` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_42` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_43` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_46` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_47` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_48` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_49` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_52` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_55` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_56` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_57` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_59` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_60` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_61` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_64` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_65` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_66` | **undecided** |
| `holidayops_core.rules.engine.x__date_rules__mutmut_67` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_19` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_21` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_32` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_33` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_34` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_52` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_53` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_54` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_55` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_56` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_57` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_58` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_63` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_64` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_65` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_66` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_68` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_69` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_70` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_71` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_72` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_73` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_74` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_75` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_81` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_85` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_86` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_87` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_92` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_93` | **undecided** |
| `holidayops_core.rules.engine.x__task_rules__mutmut_94` | **undecided** |
| `holidayops_core.extraction.health_cues.x_sentences__mutmut_12` | **undecided** |
| `holidayops_core.extraction.health_cues.x_uncovered__mutmut_4` | **undecided** |
| `holidayops_core.extraction.health_cues.x_uncovered__mutmut_5` | **undecided** |
| `holidayops_core.extraction.health_filter.x__normalised__mutmut_16` | **undecided** |
| `holidayops_core.extraction.health_filter.x_is_placeholder__mutmut_3` | **undecided** |
| `holidayops_core.extraction.health_filter.x__food_kind__mutmut_4` | **undecided** |
| `holidayops_core.extraction.health_filter.x_filter_health__mutmut_5` | **undecided** |
| `holidayops_core.extraction.alignment.x__fold__mutmut_5` | **undecided** |
| `holidayops_core.extraction.alignment.x__fold__mutmut_8` | **undecided** |
| `holidayops_core.extraction.alignment.x__fold__mutmut_13` | **undecided** |
| `holidayops_core.extraction.alignment.x__fold__mutmut_16` | **undecided** |
| `holidayops_core.extraction.alignment.x__fold__mutmut_19` | **undecided** |
| `holidayops_core.extraction.alignment.x_align__mutmut_8` | **undecided** |
| `holidayops_core.extraction.alignment.x_align__mutmut_9` | **undecided** |
| `holidayops_core.extraction.alignment.x_align__mutmut_10` | **undecided** |
| `holidayops_core.extraction.alignment.x_align__mutmut_28` | **undecided** |
| `holidayops_core.extraction.alignment.x_align__mutmut_29` | **undecided** |
| `holidayops_core.extraction.alignment.x_align__mutmut_30` | **undecided** |
| `holidayops_core.extraction.alignment.x_align__mutmut_43` | **undecided** |
| `holidayops_core.extraction.alignment.x_align__mutmut_52` | **undecided** |
| `holidayops_core.extraction.alignment.x_align__mutmut_55` | **undecided** |
| `holidayops_core.extraction.alignment.x_align__mutmut_67` | **undecided** |
| `holidayops_core.extraction.alignment.x__mapped__mutmut_17` | **undecided** |
| `holidayops_core.extraction.enrichment.x__term__mutmut_1` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_2` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_3` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_4` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_5` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_6` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_7` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_8` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_9` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_10` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_11` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_12` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_13` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_14` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_15` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_16` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_17` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_18` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_19` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_20` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_21` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x__term__mutmut_22` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x_compile_terms__mutmut_1` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x_compile_terms__mutmut_2` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x_compile_terms__mutmut_3` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x_compile_terms__mutmut_4` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x_compile_terms__mutmut_5` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x_compile_terms__mutmut_6` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x_compile_terms__mutmut_7` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x_compile_terms__mutmut_8` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.extraction.enrichment.x_normalise_text__mutmut_8` | **undecided** |
| `holidayops_core.extraction.enrichment.x_normalise_text__mutmut_9` | **undecided** |
| `holidayops_core.extraction.enrichment.x_normalise_text__mutmut_22` | **undecided** |
| `holidayops_core.extraction.enrichment.x_normalise_text__mutmut_23` | **undecided** |
| `holidayops_core.extraction.enrichment.x_normalise_text__mutmut_24` | **undecided** |
| `holidayops_core.extraction.enrichment.x_normalise_text__mutmut_25` | **undecided** |
| `holidayops_core.extraction.enrichment.x_allergen_codes__mutmut_4` | **undecided** |
| `holidayops_core.extraction.enrichment.x_allergen_codes__mutmut_22` | **undecided** |
| `holidayops_core.extraction.enrichment.x__code_order__mutmut_3` | **undecided** |
| `holidayops_core.extraction.enrichment.x__code_order__mutmut_4` | **undecided** |
| `holidayops_core.extraction.enrichment.x__code_order__mutmut_7` | **undecided** |
| `holidayops_core.extraction.enrichment.x__code_order__mutmut_9` | **undecided** |
| `holidayops_core.extraction.enrichment.x__code_order__mutmut_15` | **undecided** |
| `holidayops_core.extraction.enrichment.x__code_order__mutmut_16` | **undecided** |
| `holidayops_core.extraction.enrichment.x__code_order__mutmut_17` | **undecided** |
| `holidayops_core.extraction.enrichment.x__code_order__mutmut_18` | **undecided** |
| `holidayops_core.extraction.enrichment.x__code_order__mutmut_19` | **undecided** |
| `holidayops_core.extraction.enrichment.x__code_order__mutmut_20` | **undecided** |
| `holidayops_core.extraction.enrichment.x__code_order__mutmut_23` | **undecided** |
| `holidayops_core.extraction.enrichment.x_strictness_of__mutmut_13` | **undecided** |
| `holidayops_core.extraction.enrichment.x__normalized_class__mutmut_7` | **undecided** |
| `holidayops_core.extraction.enrichment.x__normalized_class__mutmut_14` | **undecided** |
| `holidayops_core.extraction.enrichment.x__normalized_class__mutmut_15` | **undecided** |
| `holidayops_core.extraction.enrichment.x__normalized_class__mutmut_16` | **undecided** |
| `holidayops_core.extraction.enrichment.x__normalized_class__mutmut_19` | **undecided** |
| `holidayops_core.extraction.enrichment.x__normalized_class__mutmut_21` | **undecided** |
| `holidayops_core.extraction.enrichment.x__normalized_class__mutmut_24` | **undecided** |
| `holidayops_core.extraction.enrichment.x_enrich_item__mutmut_3` | **undecided** |
| `holidayops_core.extraction.enrichment.x_enrich_item__mutmut_22` | **undecided** |
| `holidayops_core.permissions.policy.x__role__mutmut_2` | **undecided** |
| `holidayops_core.permissions.policy.x__role__mutmut_3` | **undecided** |
| `holidayops_core.permissions.policy.x__role__mutmut_4` | **undecided** |
| `holidayops_core.permissions.matrix.x__c__mutmut_1` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.permissions.matrix.x__c__mutmut_2` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.permissions.matrix.x__c__mutmut_3` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.permissions.matrix.x__c__mutmut_4` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.permissions.matrix.x__c__mutmut_5` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.permissions.matrix.x__a__mutmut_1` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.permissions.matrix.x__a__mutmut_2` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.permissions.matrix.x__a__mutmut_3` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.permissions.matrix.x__a__mutmut_4` | accepted: import-time table builder, tables checked by their own tests |
| `holidayops_core.permissions.matrix.x__a__mutmut_5` | accepted: import-time table builder, tables checked by their own tests |
