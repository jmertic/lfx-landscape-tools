#!/usr/bin/env python3
#
# Copyright this project and it's contributors
# SPDX-License-Identifier: Apache-2.0
#
# encoding=utf8

from lfx_landscape_tools.config import Config
from lfx_landscape_tools.lfxmembers import LFXMembers
from lfx_landscape_tools.lfxprojects import LFXProjects
from lfx_landscape_tools.lfxprojectseu import LFXProjectsEU
from lfx_landscape_tools.landscapemembers import LandscapeMembers
from lfx_landscape_tools.landscapeoutput import LandscapeOutput
from lfx_landscape_tools.svglogo import SVGLogo
from lfx_landscape_tools.tacagendaproject import TACAgendaProject

from datetime import datetime
from argparse import ArgumentParser
import argparse
import os
import subprocess
from os import path
import logging
import sys

class Cli:

    _starttime = None
    _defaultconfigfile = 'config.yml'

    def __init__(self):
        self._starttime = datetime.now()

        parser = ArgumentParser("Collection of tools for working with a landscape")
        parser.add_argument("-s", "--silent", action="store_true", help="Suppress all messages")
        parser.add_argument("-l", "--log", dest="loglevel", default="error",
                            choices=['debug', 'info', 'warning', 'error', 'critical'], help="logging level")
        parser.add_argument("-v", "--verbose", action='store_true', help="Verbose output")
        parser.add_argument("--logfile", default='debug.log', help="Name for the log file")
        subparsers = parser.add_subparsers(help='sub-command help')

        lfx_parent = ArgumentParser(add_help=False)
        lfx_parent.add_argument("-c", "--config", dest="configfile", default=self._defaultconfigfile,
                                help="name of YAML config file")
        lfx_parent.add_argument("-d", "--dir", dest="basedir", default=".",
                                type=self._dir_path, help="path to where landscape directory is")

        lfx_commands = [
            ("build_members", "Replace current members with latest from LFX", self.buildmembers),
            ("build_projects", "Replace current projects with latest from LFX", self.buildprojects),
            ("build_lfeuprojects", "Replace current LF Europe projects with latest from LFX", self.buildlfeuprojects),
            ("sync_projects", "Sync current projects with latest from LFX", self.syncprojects),
            ("sync_members", "Sync current members with latest from LFX", self.syncmembers),
            ("removestalelogos", "Remove any stale logos no longer used in the landscape", self.removestalelogos),
        ]

        for name, help_text, func in lfx_commands:
            sp = subparsers.add_parser(name, help=help_text, parents=[lfx_parent])
            sp.set_defaults(func=func)

        logo_parser = subparsers.add_parser("maketextlogo", help="Create a text pure SVG logo. Streams file contents to sys.stdout")
        logo_parser.add_argument("-n", "--name", required=True, help="Name to appear in logo")
        logo_parser.add_argument("--autocrop", action='store_true', help="Process logo with autocrop")
        logo_parser.set_defaults(func=self.maketextlogo)

        validlogo_parser = subparsers.add_parser("isvalidlogo", help="Checks a logo and determines if it is a valid, clean SVG or not")
        validlogo_parser.add_argument("-f", "--filename", required=True, help="Logo to check")
        validlogo_parser.set_defaults(func=self.isvalidlogo)

        val_parser = subparsers.add_parser("validatedata", help="Validate landscape data file")
        val_parser.add_argument("filename", nargs="?", default="landscape.yml", help="Landscape data file name")
        val_parser.set_defaults(func=self.validatedata)

        args = parser.parse_args()

        levels = {
            'critical': logging.CRITICAL,   # errors that mean an immediate stop
            'error': logging.ERROR,         # general errors that will effect the output
            'warn': logging.WARNING,        # errors that can be caught and corrected
            'warning': logging.WARNING,
            'info': logging.INFO,           # infomational messages
            'debug': logging.DEBUG          # messages to help debug things misbehaving ;-)
        }
        if args.verbose:
            args.loglevel = 'info'

        handlers = [logging.FileHandler(args.logfile,mode="a")]
        if not args.silent:
            handlers.append(logging.StreamHandler(sys.stdout))

        # Clear existing handlers from previous instantiations (e.g. in test suites)
        logger = logging.getLogger()
        for h in logger.handlers[:]:
            h.close()
            logger.removeHandler(h)

        logging.basicConfig(
            level=levels.get(args.loglevel.lower()),
            format="%(asctime)s [%(levelname)s] %(message)s",
            handlers=handlers
        )

        try:
            args.func(args)
        except Exception as e:
            logging.getLogger().debug(e, exc_info=True)
            parser.print_help()
        finally:
            # Clean up logging handlers to release file descriptors and eliminate ResourceWarning
            for handler in logging.getLogger().handlers[:]:
                handler.close()
                logging.getLogger().removeHandler(handler)

        logging.getLogger().info("This took {} seconds".format(datetime.now() - self._starttime))

    @staticmethod
    def run():
        Cli()

    def _load_config(self, configfile, view=None):
        try:
            with open(configfile, 'r') as config_file:
                return Config(config_file, view=view)
        except OSError as e:
            sys.exit(f"can't open '{configfile}': {e.strerror}")

    def _dir_path(self,path):
        if os.path.isdir(path):
            return path
        else:
            raise argparse.ArgumentTypeError(f"readable_dir:{path} is not a valid path")

    def buildmembers(self,args):
        config = self._load_config(args.configfile,view='members')
        landscapeoutput = LandscapeOutput(config)
        landscapeoutput.load(LFXMembers(config))
        landscapeoutput.save()

    def buildprojects(self,args):
        config = self._load_config(args.configfile,view='projects')
        landscapeoutput = LandscapeOutput(config)
        landscapeoutput.load(LFXProjects(config))
        landscapeoutput.save()

    def buildlfeuprojects(self,args):
        config = self._load_config(args.configfile,view='projects')
        landscapeoutput = LandscapeOutput(config)
        landscapeoutput.load(LFXProjectsEU(config))
        landscapeoutput.save()

    def syncprojects(self,args):
        config = self._load_config(args.configfile,view='projects')
        items = LFXProjects(config)
        logging.getLogger().info("Overlaying current Landscape data")
        items.overlay(LandscapeMembers(config))
        logging.getLogger().info("Overlaying TAC Agenda Project data")
        items.overlay(TACAgendaProject(config))
        # yes, this is intentional :). This ensures the LFX data is the predominate source of truth
        logging.getLogger().info("Overlaying LFX Projects data")
        items.overlay(LFXProjects(config))
        # also intentional, to overlay extra field dates where the TAC Agenda is the source of truth
        logging.getLogger().info("Overlaying TAC Agenda Project data 'extra' field")
        items.overlay(TACAgendaProject(config),onlykeys=['extra'])
        landscapeoutput = LandscapeOutput(config)
        landscapeoutput.load(items)
        landscapeoutput.save()

    def syncmembers(self,args):
        config = self._load_config(args.configfile,view='members')
        items = LFXMembers(config)
        logging.getLogger().info("Overlaying current Landscape member data")
        items.overlay(LandscapeMembers(config))
        # Re-overlay LFX data to keep it authoritative for fields it manages
        logging.getLogger().info("Re-overlaying LFX member data")
        items.overlay(LFXMembers(config))
        landscapeoutput = LandscapeOutput(config)
        landscapeoutput.load(items)
        landscapeoutput.save()

    def maketextlogo(self,args):
        svglogo = SVGLogo(name=args.name)

        if args.autocrop:
            svglogo.autocrop()

        sys.stdout.buffer.write(svglogo.encode("utf-8"))
        sys.stdout.buffer.flush()

    def isvalidlogo(self,args):
        svglogo = SVGLogo(filename=args.filename)
        if svglogo.is_valid():
            print("Logo is valid")
        else:
            print("Logo is not valid")

    def _extract_logos(self,data):
        """Recursively traverse parsed YAML data to find all 'logo' values."""
        logos = []
        if isinstance(data, dict):
            for key, value in data.items():
                if key == "logo" and value is not None:
                    logos.append(value)
                else:
                    logos.extend(self._extract_logos(value))
        elif isinstance(data, list):
            for item in data:
                logos.extend(self._extract_logos(item))
        return logos

    def removestalelogos(self,args):
        config = self._load_config(args.configfile)
        landscape = LandscapeMembers(config,load_data=False).load_landscape_yaml(errors='strict')
        if not self._valid_cleanup_landscape(landscape):
            sys.exit("Cannot remove stale logos: landscape could not be loaded or has an invalid structure")
        logos = self._extract_logos(landscape)

        with os.scandir(os.path.join(config.basedir,config.hosted_logos_dir)) as hostedlogos:
            for hostedlogo in hostedlogos:
                if hostedlogo.name not in logos:
                    logging.getLogger().info(f"`{hostedlogo.name}` not used in landscape - deleting.")
                    try:
                        os.remove(hostedlogo.path)
                    except FileNotFoundError:
                        logging.getLogger().warning("File was already deleted or does not exist.")
                    except PermissionError:
                        logging.getLogger().exception("Permission denied: file may be open or read-only.")

    def _valid_cleanup_landscape(self, landscape):
        if not isinstance(landscape, dict):
            return False
        roots = [key for key in ('categories', 'landscape') if key in landscape]
        if len(roots) != 1 or not isinstance(landscape[roots[0]], list):
            return False
        for category in landscape[roots[0]]:
            if (not isinstance(category, dict) or not isinstance(category.get('name'), str)
                    or not category['name'] or not isinstance(category.get('subcategories'), list)):
                return False
            for subcategory in category['subcategories']:
                if (not isinstance(subcategory, dict) or not isinstance(subcategory.get('name'), str)
                        or not subcategory['name'] or not isinstance(subcategory.get('items'), list)):
                    return False
                for item in subcategory['items']:
                    if not isinstance(item, dict) or any(
                        not isinstance(item.get(key), str) or not item[key]
                        for key in ('name', 'homepage_url', 'logo')
                    ):
                        return False
        return True

    def validatedata(self,args):
        schema = "https://raw.githubusercontent.com/cncf/landscape2/refs/heads/main/docs/config/schema/data.schema.json"
        filename = args.filename
        subprocess.run("check-jsonschema --schemafile {schema} {filename}".format(schema=schema,filename=filename), shell=True)
